# vision/: senzori + safety (Dev C)

Transforma semnale (sintetice, video) in `SensorReading` (contract #3), da nivelul de alerta pe zone (contract #6) si prinde frauda la recompense.

Testele, din radacina repo-ului:

```
..\.venv\Scripts\python.exe -m pytest vision/ -q -m "not slow"   # ~15 s, fara model
..\.venv\Scripts\python.exe -m pytest vision/ -q -m slow         # ~40 s: LWCC pe un cadru din clip si pe clip
```

## Pentru server (Dev D): tiers

`vision/tiers.py` e doar NumPy (un test verifica ca nu incarca torch/cv2/lwcc), deci se poate importa in procesul FastAPI.

```python
TierEngine(baseline_s=1800, hold_s=120, min_samples=10, hold_real_s=10)
engine.update(reading: dict, now_real=None) -> tuple[str, dict | None]   # (tier, Alert sau None)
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
- `ts` e in secunde de simulare; histerezisul (120 s) si baseline-ul (30 min) sunt in aceleasi unitati. La viteza 60, 2 minute simulate = 2 s reale, asa ca histerezisul are si un minim de **10 s reale**: tier-ul coboara abia dupa 120 s simulate SI 10 s reale fara citiri la nivelul lui, la orice viteza.
- Timpul real e `time.monotonic()` la fiecare `update`. Serverul nu trebuie sa faca nimic in plus. Cine ruleaza date mai repede decat in realitate (teste, `--fast`) da `now_real` = secunda planificata a citirii.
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
    blocking = [f for f in flags if f != "unusual_pattern"]
    if e["type"] == "claim" and blocking:
        return {"ok": False, "flags": flags}   # fara vizita verificata, fara recompensa
    ...                                        # "unusual_pattern" singur: claim acceptat, marcat in /ops
```

Flag-uri posibile: `impossible_travel`, `too_fast`, `burst`, `duplicate`, `farming` (reguli: refuzati claim-ul) si `unusual_pattern` (modelul, doar dupa `det.fit_model()`, apelat din cand in cand, de exemplu la 10 minute simulate: aratati-l in /ops pentru review, nu refuzati pe baza lui). Un cod rotit (camp optional `code` pe claim) e verificat la `duplicate`; contractul nu il cere, deci daca lipseste se verifica doar perechea (participant, boost).

## Citiri false pentru integrare (pana merge CV-ul)

```
..\.venv\Scripts\python.exe -m vision.fake_sensor --zones stage_main,bar_east --spike stage_main@60
```

- trimite cate un `SensorReading` pe zona la fiecare 2 s la `POST /api/sensor`; `--spike ZONA@SECUNDE` adauga un val (+3/m² in 60 s)
- `ts` = `State.t` de la `GET /api/state` cand serverul raspunde; altfel `--t0` + secundele scurse
- daca serverul nu raspunde, citirea merge pe stdout si in `vision/out/readings.jsonl` (o citire pe linie, ignorat de git); serverul e reincercat la 10 s, nu la fiecare citire
- un `TierEngine` local afiseaza fiecare alerta, deci se vede schimbarea de tier si fara server
- `--dry-run --fast` = fara server si fara asteptare (cateva secunde pentru 10 minute simulate)
- `source` e `cv` implicit, pentru ca tine locul modulului CV; `--source sim` daca vreti altfel

Din cod: `make_reading(...)`, `validate_reading(r) -> list[str]`, `SensorSink(url).send(r) -> "posted" | "file"` in `vision/sensor_out.py`.

## Repetitie de integrare (criteriul 6, fara serverul real)

`vision/tests/test_integration.py` porneste un server-stub pe HTTP care face exact ce cere snippet-ul de la „Pentru server (Dev D): tiers”: `POST /api/sensor` → `TierEngine.update` → tier + Alert, iar `GET /api/state` → `{"t": ...}`. `fake_sensor` si `vision.run` (pe clipul real, testul lent) trimit citirile prin HTTP, ca spre FastAPI. Testul verifica:
- toate citirile ajung la server si niciuna nu cade in fisier;
- `ts` vine din `State.t`;
- alerta warning apare **la server** in ≤ 30 s de la spike, cu cheile din contractul #6;
- zona calma ramane `normal`.

Daca testele astea trec si serverul real nu, problema e in lipitura, nu in `vision/`.

Cand serverul raspunde **4xx** (de exemplu modelul pydantic nu se potriveste cu contractul), citirea merge in fisier, motivul apare pe stderr (`[sensor] server refused the reading: 422 ...`), iar urmatoarea citire e trimisa normal. Doar un server cazut sau un 5xx e reincercat abia dupa 10 s.

## CV pe video

```
..\.venv\Scripts\python.exe -m vision.run --camera cam_square
..\.venv\Scripts\python.exe -m vision.run --camera cam_square --dry-run --inject-spike-at 30 --show
```

La fiecare 2 s: un cadru → LWCC (DM-Count, ShanghaiTech A) da harta de densitate → suma in poligonul zonei = oameni in zona → impartit la aria reala a poligonului (prin omografie) = pers/m². Cadrul de peste 0,2 s → flux optic Farneback → viteze pe sol (m/s) → varianta locala a vitezelor → presiunea Helbing = densitate × varianta. Rezultatul pleaca drept `SensorReading` (source `cv`), la fel ca la `fake_sensor`.

- **Camere** in `vision/cameras.json`, cu puncte normalizate (0..1), deci merg la orice rezolutie. Pentru o camera noua: `python -m vision.calibrate --video ...`, dai click pe poligon si apoi pe 4 puncte de sol, iar dimensiunile lor in metri le pui in `ground_m`.
- **`cam_square`** (piata vazuta de sus, 74 s, in bucla) e clipul de test. Calibrarea e **aproximativa**: nu avem puncte masurate pe sol, asa ca scara e estimata din latimea umerilor. Densitatile sunt orientative (2,3-2,6 pers/m² pe clip, cu `count_scale`), dar o crestere se vede corect.
- **`count_scale`** (in `cameras.json`, implicit 1) inmulteste numarul din zona, deci si densitatea si presiunea. Pe `cam_square` e **1,34**: DM-Count SHA la 640 px numara cu ~25% sub o numaratoare manuala (124 de capete marcate de mana pe 8 celule ale cadrului de la 8 s, fata de 92,3 de la model). La 640 px modelul pierde capetele mici din fundal; la 1280 px ar numara corect (+0,3%), dar o citire dureaza ~2,5 s, peste intervalul de 2 s. E o corectie medie pe zona: pe celule separate raportul variaza intre 0,7 si 2,8. Cu factorul, in zona sunt ~550-650 de oameni (476 fara el). RF-DETR (detector de persoane) a vazut doar 26-46 din cei 124: din unghiul asta, in grupuri dense, un detector nu e o alternativa.
- **Masurat pe laptopul de demo:** ~1,1 s pe citire (0,6 s modelul la 640 px, ~0,45 s decodarea video), deci intervalul de 2 s are rezerva. Pe clip, fara spike: 40 de citiri, toate `normal`. Cu `count_scale` 1,34 si `--inject-spike-at 20` (×2,5 in 60 s): **warning la +8 s** (3,1/m²: pragul absolut de 3 si abaterea + CUSUM cad pe aceeasi citire, asa ca advisory nu mai apare separat), **critical la +14 s** (3,5/m², abatere 6,3), apoi 4/m² la +22 s si peste 5/m² la +42 s; fereastra de demo (`..\demo\show.py`, local, in afara repo-ului) da aceeasi succesiune. Cu procesorul incins (frecventa la ~62%), o citire a urcat la ~3,4 s, peste intervalul de 2 s: inainte de demo, laptopul in priza si odihnit.
- **Confidentialitate:** cadrele stau doar in memorie; nu se salveaza nimic, nu exista detectie de fete, nimeni nu e identificat. Din proces ies doar numere.
- `zone_id` din `cameras.json` e **`stage_east`**, o zona din `shared/scenarios/saturday.json` (serverul refuza cu 422 citirile pe zone care nu sunt in scenariu). De ce ea: e tinta cea mai des aleasa de balancer-ul din `sim/` (73 din 168 de boost-uri pe seara de sambata), deci un val vazut de camera opreste vizibil boost-urile spre zona (regula 1, circuit breaker). Camera vede o parte a zonei (un punct aglomerat), nu toata scena: densitatea ei e locala, cea din `State` e media zonei din simulare. Replay-urile din `vision/replays/` au acelasi `zone_id`. Cu `zone_area_m2` setat, `count` = densitate × aria zonei; cu `null`, e numarul de oameni din zona (poligonul camerei), corectat cu `count_scale`. In consola apare ca „in zona”.
- Weights-urile LWCC se descarca la prima rulare in `<drive>:\.lwcc\weights` (un bug din lwcc le pune la radacina drive-ului).

| CV | Alegerea | De ce / alternativa |
|---|---|---|
| Numarare | harta de densitate (LWCC: DM-Count SHA, rezerva CSRNet SHB) | in multimi dense oamenii se suprapun si un detector (YOLO, RF-DETR) ii rateaza; harta de densitate e antrenata exact pe asta, iar suma ei pe zona da numarul |
| Pixeli → metri | omografie din 4 puncte de sol | un singur factor px/m greseste de 2× intre marginea apropiata si cea departata a unei imagini oblice |
| Miscare | flux optic Farneback (OpenCV), dens, pe imagine gri de 480 px | o viteza pentru fiecare pixel, fara sa urmarim persoane (nimeni nu e identificat); tracking-ul ar cere un detector care cedeaza tocmai in multimi dense |
| Varianta vitezelor | abaterea fata de media LOCALA (Gauss), mediata pe zona | o procesiune care merge unitar are varianta mica; oameni impinsi in directii diferite au varianta mare, chiar la aceeasi densitate |
| Cadre pentru flux | la 0,2 s distanta | la 50-60 fps doua cadre consecutive aproape nu difera |
| Spike demo | `--inject-spike-at S --spike-factor 2.5 --spike-ramp 60` | rampa de 60 s arata escaladarea in trepte (pe `cam_square`, cu `count_scale`: normal → warning → critical, la 6 s distanta); cu 20 s sare direct la critical |

## Cum decide (si de ce asa)

| Ce | Alegerea | De ce / alternativa |
|---|---|---|
| Abaterea fata de normal | z robust: (x − mediana) / (1,4826 · MAD), pe ultimele 30 min ale zonei | media si σ sunt trase de cateva glitch-uri (blitz, cadru prost) si o anomalie reala pare normala; mediana/MAD le ignora. 1,4826 face MAD comparabil cu σ, ca pragurile 2,5 / 3,5 / 5 (Drishti) sa insemne „sigme” |
| Prag minim la numitor | 0,1 pers/m² (densitate), 0,002 /s² (presiune) | cu MAD = 0 (zona constanta, date din simulare) z ar exploda; sub 0,1 pers/m² suntem sub precizia senzorului |
| Crestere care se aduna | CUSUM unilateral pe z: S = max(0, S + z − k), alarma la S > h | prinde un val care urca constant sub pragurile de z, inainte sa treaca de 4/m²; un prag fix ar astepta |
| k la CUSUM | 1,5 (manualul da 0,5) | o umplere liniara da z ≈ 1,35 fata de mediana pe 30 min, oricat de repede ar urca; cu k = 1,5 umplerea normala a unei scene nu da warning, un salt brusc da |
| Reguli relative doar de la 2 pers/m² | z, CUSUM si presiunea pornesc la densitatea de planificare in aer liber | sub 2/m² o crestere relativa nu e un risc; altfel ops ar primi alerte la fiecare umplere de la gol |
| 2 citiri la rand peste prag (z) | z efectiv = min(z acum, z precedent) | un singur cadru zgomotos (p ≈ 1/4000 pentru z ≥ 3,5) nu trebuie sa porneasca circuit breaker-ul; costa 2 s de intarziere |
| Histerezis | tier = cel mai sever tier brut din ultimele 120 s simulate sau 10 s reale (care e mai lung) | fara el, o zona la prag schimba tier-ul la fiecare citire si circuit breaker-ul clipeste. Minimul real exista pentru ca la viteza 60 cele 120 s simulate sunt 2 s reale. Masurat pe serverul real cu spike-ul de demo: inainte, critical → normal → advisory in 12 s, cu o alerta in plus; acum critical tine 16 s, apoi advisory, fara alerta in plus |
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

Regulile vin inaintea unui model pentru ca fiecare flag are un motiv pe care il intelege ops si il poate audita sponsorul, si merg de la primul claim, fara date de antrenare.

**Peste reguli: Isolation Forest.** Dupa `det.fit_model()` (de la 50 de claim-uri in sus), claim-urile care scapa de toate regulile, dar nu seamana cu ale nimanui altcuiva in seara respectiva, primesc `unusual_pattern`.
- **Pe server e activ:** o seara incepe fara claim-uri, asa ca serverul porneste detectorul cu `FraudDetector(zones, prior_rows=honest_claim_rows(), model=synthetic_model())`. Asta inseamna 2000 de claim-uri cinstite sintetice: 1-2 pe ora; ritm lognormal in jur de 1,25 (70%), 2-5 (20%), fara zona de plecare (10%). Detectorul se reantreneaza la 10 claim-uri reale (`training_rows`, `use_model`). Cu amestecul asta, pe seed-urile 42, 1, 7 si 3, modelul marcheaza ritmul 0,5-0,65 si nimic intre 0,7 si 3. Fara cei 20% lenti, golul dintre 2 si 5 era rar populat, iar cei care merg incet erau marcati. Cu 400 de randuri in loc de 2000, zona marcata se muta de la un seed la altul.
- **Feature-uri:** claim-uri in ultima ora si ritmul (timp de la accept / timp de mers).
- **De ce nesupervizat:** nu avem frauda etichetata, iar frauda e rara.
- **Exemplu din teste:** cineva care face 4 claim-uri intr-o ora, fiecare la 0,6 × timpul de mers, e chiar peste limita regulii `too_fast` (0,5 ×). Modelul il prinde pe 30/30 seed-uri, cu 1,3% alarme false pe claim-uri cinstite.
- **Doua feature-uri, nu trei.** Cu „minute de la accept”, care e aproape aceeasi informatie ca ritmul, prindea doar 20/30: dimensiunile redundante dilueaza izolarea. Isolation Forest nici nu extrapoleaza: un punct in afara intervalului de antrenare e tratat ca marginea, deci datele „cinstite” trebuie sa fie variate.
- **Folosire:** `unusual_pattern` e pentru review in /ops, nu pentru a refuza singur o recompensa.

## Pentru predare (criteriul 9): ce foloseste vision/

Librariile serverului si ale web-ului sunt in README-ul principal, sectiunea „Librarii, licente, modele si date”. Versiunile sunt cele din `vision/requirements.txt`, iar licentele sunt luate din metadatele pachetelor instalate.

| Componenta | Versiune | Licenta | La ce o folosim |
|---|---|---|---|
| NumPy | 2.5.4 | BSD-3-Clause (+ altele permisive) | tot calculul din tiers, fraud, synthetic |
| scikit-learn | 1.10.0 | BSD-3-Clause | `IsolationForest` (stratul optional de anti-frauda) |
| requests | 2.34.2 | Apache-2.0 | POST /api/sensor, GET /api/state |
| OpenCV (opencv-python) | 5.1.0.95 | Apache-2.0 | citire video, flux optic Farneback, omografie, fereastra de calibrare |
| PyTorch / torchvision (CPU) | 2.15.0 / 0.29.2 | Apache-2.0 / BSD (+ altele permisive) | ruleaza modelul de numarare |
| lwcc (github.com/tersekmatija/lwcc) | 0.0.7 | MIT | arhitecturile DM-Count / CSRNet si weights-urile pre-antrenate |
| pytest | 9.2.0 | MIT | teste |

**Modele si date:**
- **Modele.** DM-Count (Wang et al., NeurIPS 2020) e modelul principal, CSRNet (Li et al., CVPR 2018) e rezerva. Ambele vin **pre-antrenate** prin lwcc, pe ShanghaiTech Part A, respectiv Part B (Zhang et al., CVPR 2016). Noi nu am antrenat si nu am ajustat niciun model.
- **Clipuri de test.** Sunt in `..\crowd_vids`, in afara repo-ului: Pexels, ID-uri 12310138, 14968258 si 15544657 (cel din urma e `cam_square`). Nu le punem in git.
- **Imaginea de test.** Nu mai folosim o imagine separata. Testul lent numara pe primul cadru din clipul Pexels 15544657 (`cam_square`); DM-Count da ~590. Inainte folosea `..\crowd.jpg`, a carei sursa nu era notata nicaieri, asa ca am inlocuit-o cu un cadru dintr-o sursa cunoscuta.
- **Date sintetice.** `vision/synthetic.py`, seed 42. Nu exista date personale reale nicaieri in `vision/`.

**Unelte AI:**
- **Claude Code (Claude Opus 5.5).** A scris codul si testele din `vision/`, la cererea lui Dev C. Deciziile, masuratorile si ce nu a mers sunt in `docs/LOG.md`, iar motivele fiecarei metode sunt in tabelele de mai sus.
- **Dev C (Razvan).** Codul si testele din `vision/` le-a scris Claude Code, la cererea lui. Razvan a stabilit ce se construieste si in ce ordine si a aprobat schimbarile de contract (de exemplu `accepted` si `opt_in`, sambata la 12:55). A decis, printre altele: modul demo cu oferte automate, revenirea balancer-ului pe incarcarea de acum, culorile de pe `/ops` legate de pragul de 3 oameni/m², butoanele de scenariu doar pe laptop. A verificat cap-coada pe un telefon real, prin tunel: sambata la 19:20, oferta, acceptul, confirmarea vizitei si vizita pe `/ops`. Tot el a pornit serverul si tunelul pentru demo. Sursa: `docs/LOG.md`.
- **Nimic din `vision/` nu apeleaza un LLM la rulare.** Textele alertelor sunt template-uri fixe (regula 6).

## Demo fara model (replay)

CV-ul a rulat o data pe clip, iar citirile sunt in `vision/replays/`: `cam_square_spike.jsonl` (spike la 20 s, ×2,5 in 105 s, 64 de citiri) si `cam_square_calm.jsonl` (o bucla a clipului de 74 s, 37 de citiri, toate `normal`). Fiecare are un `.meta.json` cu setarile.

```
..\.venv\Scripts\python.exe -m vision.run --replay vision/replays/cam_square_spike.jsonl        # la server
..\.venv\Scripts\python.exe -m vision.run --replay vision/replays/cam_square_calm.jsonl --loop
```

Replay-ul trimite exact citirile inregistrate, la ritmul lor; doar `ts` e nou (State.t de la server). Nu incarca modelul si nu deschide video-ul, deci un laptop incins nu mai incetineste demo-ul. Rampa implicita a spike-ului e acum 105 s: pe `cam_square` apar toate cele 4 niveluri (advisory 30 s / 2,99 pe m², warning 32 s / 3,25, critical 50 s / 3,94); advisory tine o singura citire (2 s), pentru ca regulile relative urca repede. Reinregistrare: `python -m vision.run --dry-run --fast --max-readings 64 --inject-spike-at 20 --record vision/replays/cam_square_spike.jsonl --out <fisier temporar>`.
