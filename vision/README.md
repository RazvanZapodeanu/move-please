# vision/: senzori + safety (Dev C)

Transforma semnale (sintetice, video) in `SensorReading` (contract #3), da nivelul de alerta pe zone (contract #6) si prinde frauda la recompense.

Testele, din radacina repo-ului:

```
..\.venv\Scripts\python.exe -m pytest vision/ -q -m "not slow"
```

## Pentru server (Dev D): tiers

`vision/tiers.py` e doar NumPy (un test verifica ca nu incarca torch/cv2/lwcc), deci se poate importa in procesul FastAPI.

```python
TierEngine(baseline_s=1800, hold_s=120, min_samples=10)
engine.update(reading: dict) -> tuple[str, dict | None]   # (tier, Alert sau None)
engine.tier(zone_id: str) -> str                           # "normal" | "advisory" | "warning" | "critical"
engine.tiers() -> dict[str, str]                           # toate zonele vazute
```

```python
from vision.tiers import TierEngine, TIER_LEVEL

engine = TierEngine()  # unul pe proces; tine starea pe fiecare zona

@app.post("/api/sensor")
async def sensor(reading: dict):              # SensorReading, contract #3
    tier, alert = engine.update(reading)
    state_tiers[reading["zone_id"]] = tier    # -> State.zones[].tier
    if alert:                                 # Alert, contract #6; vine doar cand tier-ul urca
        alerts.append(alert)                  # -> State.alerts pe /ws/dashboard
    return {"tier": tier}

# circuit breaker (regula dura 1): zona blocata daca
blocked = TIER_LEVEL[engine.tier(zone_id)] >= TIER_LEVEL["warning"]
```

De stiut:
- `ts` e in secunde de simulare; histerezisul (120 s) si baseline-ul (30 min) sunt in aceleasi unitati. La viteza 60, 2 minute simulate = 2 s reale.
- Citirile unei zone trebuie sa vina in ordinea lui `ts` si dintr-o singura sursa (cv sau sim). Daca amestecati sursele pe aceeasi zona, folositi cate un `TierEngine` pe sursa.
- Nu e thread-safe: apelati-l din handlere `async def` (un singur event loop) sau puneti un lock.
- `alert["needs_ack"]` e `True` pentru warning si critical; confirmarea vine pe `/api/ack/{alert_id}`.
- Textele (`reason`, `suggested`) sunt doar template-uri (regula 6) si merg doar la ops, niciodata la public (regula 5).

## Cum decide (si de ce asa)

| Ce | Alegerea | De ce / alternativa |
|---|---|---|
| Abaterea fata de normal | z robust: (x − mediana) / (1,4826 · MAD), pe ultimele 30 min ale zonei | media si σ sunt trase de cateva glitch-uri (blitz, cadru prost) si o anomalie reala pare normala; mediana/MAD le ignora. 1,4826 face MAD comparabil cu σ, ca pragurile 2,5 / 3,5 / 5 (Drishti) sa insemne „sigme” |
| Prag minim la numitor | 0,1 pers/m² (densitate), 0,002 /s² (presiune) | cu MAD = 0 (zona constanta, date din simulare) z ar exploda; sub 0,1 pers/m² suntem sub precizia senzorului |
| Crestere care se aduna | CUSUM unilateral pe z: S = max(0, S + z − k), alarma la S > h | prinde un val care urca constant sub pragurile de z, inainte sa treaca de 4/m²; un prag fix ar astepta |
| k la CUSUM | 1,5 (manualul da 0,5) | o umplere liniara da z ≈ 1,35 fata de mediana pe 30 min, oricat de repede ar urca; cu k = 1,5 umplerea normala a unei scene nu da warning, un salt brusc da |
| Reguli relative doar de la 2 pers/m² | z, CUSUM si presiunea pornesc la densitatea de planificare in aer liber | sub 2/m² o crestere relativa nu e un risc; altfel ops ar primi alerte la fiecare umplere de la gol |
| 2 citiri la rand peste prag (z) | z efectiv = min(z acum, z precedent) | un singur cadru zgomotos (p ≈ 1/4000 pentru z ≥ 3,5) nu trebuie sa porneasca circuit breaker-ul; costa 2 s de intarziere |
| Histerezis | tier = cel mai sever tier brut din ultimele 120 s | fara el, o zona la prag schimba tier-ul la fiecare citire si circuit breaker-ul clipeste |
| Baseline inghetat | in warning/critical nu adaugam citiri in baseline | un val lung ar deveni „normal” si alerta s-ar stinge singura |
| Pragurile absolute | 3 / 4 / 5 pers/m², fara warm-up | functioneaza si pe prima citire a unei zone; Stockton: peste 4/m² multimea e instabila |

Verificat pe date sintetice (`vision/synthetic.py`, seed 42, plus 30-100 de seed-uri la dezvoltare): spike-ul da warning in 10-16 s (criteriul 6 cere ≤ 30 s), 0 warning-uri false in 2 ore de zgomot, 0 warning-uri la o umplere lenta 1 → 3,5/m² in 90 min, CUSUM prinde un salt de +0,25/m² in ≤ 44 s.
