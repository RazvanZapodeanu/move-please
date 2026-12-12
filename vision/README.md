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

## Pentru server (Dev D): anti-frauda

```python
FraudDetector(zones)                 # zones = lista de Zone din scenariu (contract #1), pentru timpii de mers
det.add_boost(boost: dict)           # la fiecare Boost creat (contract #4): to_zone si targets
det.check(event: dict) -> list[str]  # AttendeeEvent (contract #5); [] = ok
det.flags(attendee_id) -> Counter    # toate flag-urile unui participant
```

```python
from vision.fraud import FraudDetector

det = FraudDetector(scenario["zones"])

@app.post("/api/event")
async def event(e: dict):
    flags = det.check(e)                       # apelati pentru TOATE evenimentele, in ordinea ts
    if e["type"] == "claim" and flags:
        return {"ok": False, "flags": flags}   # fara vizita verificata, fara recompensa
    ...
```

Flag-uri posibile: `impossible_travel`, `too_fast`, `burst`, `duplicate`, `farming`. Un cod rotit (camp optional `code` pe claim) e verificat la `duplicate`; contractul nu il cere, deci daca lipseste se verifica doar perechea (participant, boost).

## Citiri false pentru integrare (pana merge CV-ul)

```
..\.venv\Scripts\python.exe -m vision.fake_sensor --zones stage_main,bar_main_1 --spike stage_main@60
```

- trimite cate un `SensorReading` pe zona la fiecare 2 s la `POST /api/sensor`; `--spike ZONA@SECUNDE` adauga un val (+3/m² in 60 s)
- `ts` = `State.t` de la `GET /api/state` cand serverul raspunde; altfel `--t0` + secundele scurse
- daca serverul nu raspunde, citirea merge pe stdout si in `vision/out/readings.jsonl` (o citire pe linie, ignorat de git); serverul e reincercat la 10 s, nu la fiecare citire
- un `TierEngine` local afiseaza fiecare alerta, deci se vede schimbarea de tier si fara server
- `--dry-run --fast` = fara server si fara asteptare (cateva secunde pentru 10 minute simulate)
- `source` e `cv` implicit, pentru ca tine locul modulului CV; `--source sim` daca vreti altfel

Din cod: `make_reading(...)`, `validate_reading(r) -> list[str]`, `SensorSink(url).send(r) -> "posted" | "file"` in `vision/sensor_out.py`.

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

### Anti-frauda: de ce asa

| Regula | Cand da flag | De ce / alternativa |
|---|---|---|
| impossible_travel | doua claim/checkin in zone diferite, mai apropiate in timp decat jumatate din drumul pe jos | factorul 0,5 = nimeni nu traverseaza festivalul de 2 ori mai repede decat mersul normal, mai ales prin multime; timpii vin din graful de zone (Dijkstra pe `neighbors.walk_s`), nu din GPS |
| too_fast | claim mai devreme de 0,5 × drumul de la locul unde a acceptat pana la zona boost-ului | prinde codul primit de la un prieten aflat deja acolo |
| burst | peste max(10, 20% din targets) claim-uri pe acelasi boost intr-un minut | un grup care isi da codul pe chat produce un varf pe care o mutare reala, intinsa pe minute, nu il are |
| duplicate | acelasi participant + boost de doua ori, sau acelasi cod refolosit | cea mai ieftina frauda; in productie codul se roteste la 30 s si tap-ul pe bratara e unic |
| farming | ≥ 3 cicluri leave → checkin in aceeasi zona in 30 min | cineva care intra si iese doar ca sa prinda boost-uri; 3 intoarceri pe seara sunt normale |

Regulile vin inaintea unui model pentru ca fiecare flag are un motiv pe care il intelege ops si il poate audita sponsorul, si merg de la primul claim, fara date de antrenare. Un Isolation Forest peste (claims pe ora, distanta, timp accept → claim) e urmatorul pas, ca sa prinda tipare pe care nu le-am scris ca regula.
