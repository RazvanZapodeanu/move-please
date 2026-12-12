# server/: FastAPI, REST + WebSockets (Dev D)

Din radacina repo-ului:

```
..\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
..\.venv\Scripts\python.exe -m uvicorn server.main:app --port 8000
..\.venv\Scripts\python.exe -m pytest server/ -q
```

## Ce merge acum

| Endpoint | Ce face |
|---|---|
| `GET /api/state` | ultimul `State` (contract #2) |
| `WS /ws/dashboard` | un `State` imediat la conectare, apoi cate unul la 0,5 s (2 Hz) |
| `POST /api/sensor` | `SensorReading` (contract #3) → `vision.tiers` → `State.zones[].tier` si `State.alerts`; raspunde `{"tier": ...}` |

**Pentru Dev B:** `ws://127.0.0.1:8000/ws/dashboard` (de ce nu `localhost`: mai jos), fiecare mesaj e un `State` intreg (JSON text), nu o diferenta. Serverul nu asteapta nimic de la pagina. Daca pagina e prea lenta (> 0,4 s la un mesaj) sau conexiunea pica, serverul o uita: pagina trebuie sa se reconecteze singura. CORS e deschis pentru `http://localhost:3000` si `http://127.0.0.1:3000`, ca `/ops` sa poata face `fetch` pe `/api/state`.

## Starea e mock (pana e gata simularea lui Dev A)

`server/mock_state.py`: o seara determinista (seed 42), viteza 60 (4 ore in 4 minute), `t = 0` la 20:00.
- **Zone:** 10 zone fictive (regula 7), cu id-urile pe care le folosesc deja `vision/` (`stage_main`, `bar_main_1`, `exit_e1`). Cand Dev A pune `shared/scenarios/saturday.json`, id-urile trebuie aliniate.
- **Incarcare:** fiecare zona urmeaza o curba sinusoidala plus zgomot mic. `stage_main` si `bar_main_1` trec de 0,85 (fierbinti), iar `bar_east_2` sta sub 0,5 (rece).
- **Boost:** la fiecare 30 de minute simulate apare un boost mock de 15 minute, `bar_main_1` → `bar_east_2`, cu 120 de tinte (10% din capacitatea barului; regula 2 permite cel mult 20%). Boost-ul dispare daca zona tinta e in warning sau critical (regula 1).
- **Tier si alerte:** nu le inventeaza mock-ul. Toate zonele sunt `normal` si `alerts` e gol pana vin citiri pe `POST /api/sensor`.
- **Metrici:** sunt de umplutura (`exit_rate_ppm` = 0, acceptare fixa 12%). Nu le folositi drept rezultat.

## POST /api/sensor (legat ca in vision/README.md)

```
..\.venv\Scripts\python.exe -m vision.fake_sensor --spike stage_main@60
```

Masurat cu uvicorn real si comanda de mai sus: `stage_main` trece in warning la 72 s (12 s dupa inceputul spike-ului; criteriul 6 cere ≤ 30 s) si in critical la 78 s. Alerta apare in `State.alerts` la urmatorul tick (≤ 0,5 s). Au ajuns toate cele 100 de citiri, cu 0 erori in log-ul serverului.

- **Validare:** modelul pydantic `SensorReading` urmeaza contractul #3 si aceleasi limite ca `vision.sensor_out.validate_reading`: densitate ≤ 12/m², `confidence` ≤ 1, fara campuri in plus, fara NaN sau infinit. Orice altceva primeste 422, iar senzorul scrie motivul pe stderr si trimite mai departe.
- **Un `TierEngine` pe sursa** (`cv`, `sim`...), cum cere README-ul din `vision/` cand sursele se amesteca pe aceeasi zona. Tier-ul zonei e cel mai sever dintre surse: o citire calma din simulare nu ascunde ce vede camera.
- **Id-uri de alerta:** fiecare `TierEngine` numara de la `al_0001`, asa ca serverul le renumeroteaza in ordinea sosirii, ca `/api/ack/{alert_id}` sa fie neambiguu.
- **Regula 1:** boost-ul mock spre o zona in warning sau critical dispare din `State` (test: `test_warning_on_the_target_zone_stops_the_mock_boost`). Balancer-ul real va face la fel, cu `TIER_LEVEL[tier] >= TIER_LEVEL["warning"]`.
- **Repetitia pentru criteriul 6** cu serverul adevarat: `test_fake_sensor_spike_reaches_the_real_server` porneste uvicorn si ruleaza `fake_sensor` cu spike prin HTTP. Toate citirile ajung (niciuna in fisier), iar `stage_main` ajunge in warning cu alerta din contractul #6.
- **Ce nu face inca:** densitatea si presiunea din citire nu inlocuiesc valorile mock din `State.zones`, deci pe harta o zona poate fi in warning cu densitatea mock (~1,4/m²). Cum se combina simularea cu senzorii se decide cand vine simularea lui Dev A.

## 127.0.0.1, nu localhost (Windows)

Pe laptopul de demo, o cerere la `http://localhost:8000` dura **2,04 s**, iar la `http://127.0.0.1:8000` dura **0,006 s**. Cauza: pe Windows, `localhost` incearca intai IPv6 (`::1`), iar uvicorn asculta doar pe IPv4. Cu `--host ::` merge `localhost`, dar pica `127.0.0.1`.

Inainte de fix, `fake_sensor` ramanea in urma cu ~22 s, iar serverul vedea warning-ul la ~94 s in loc de 72 s. De aceea `vision/sensor_out.py` trimite acum implicit la `127.0.0.1`.

**Recomandare:** folositi `127.0.0.1:8000` si in `web/` (variabila pentru WebSocket) si la `cloudflared tunnel --url http://127.0.0.1:8000`. Pentru cloudflared nu am masurat, dar motivul e acelasi.

## Decizii

| Ce | Alegerea | De ce |
|---|---|---|
| Ritmul de 2 Hz | program fix (`next_at += 0,5`), nu `sleep(0,5)` dupa fiecare trimitere | altfel fiecare tick intarzie cu timpul de lucru si rata scade sub 2 Hz |
| Serializare | `json.dumps` o data pe tick, acelasi text la toate ecranele | nu serializam starea de N ori |
| Ecran lent | timeout 0,4 s la trimitere, apoi conexiunea e scoasa | un singur client lent (tunel, telefon) nu poate intarzia restul |
| Primul mesaj | trimis la conectare, abia apoi socket-ul intra in lista de broadcast | pagina nu sta goala 0,5 s, iar doua corutine nu scriu niciodata pe acelasi socket |
| Stare in memorie | un obiect `Hub` per aplicatie, atins doar din event loop | fara lock-uri; testele isi fac o aplicatie noua cu `create_app()` |

Codul din `server/` e scris de Claude Code (Claude Opus 5.5) la cererea lui Razvan (Dev C, care a preluat si partea lui Dev D).
