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

**Pentru Dev B:** `ws://localhost:8000/ws/dashboard`, fiecare mesaj e un `State` intreg (JSON text), nu o diferenta. Serverul nu asteapta nimic de la pagina. Daca pagina e prea lenta (> 0,4 s la un mesaj) sau conexiunea pica, serverul o uita: pagina trebuie sa se reconecteze singura. CORS e deschis pentru `http://localhost:3000`, ca `/ops` sa poata face `fetch` pe `/api/state`.

## Starea e mock (pana e gata simularea lui Dev A)

`server/mock_state.py`: o seara determinista (seed 42), viteza 60 (4 ore in 4 minute), `t = 0` la 20:00.
- **Zone:** 10 zone fictive (regula 7), cu id-urile pe care le folosesc deja `vision/` (`stage_main`, `bar_main_1`, `exit_e1`). Cand Dev A pune `shared/scenarios/saturday.json`, id-urile trebuie aliniate.
- **Incarcare:** fiecare zona urmeaza o curba sinusoidala plus zgomot mic. `stage_main` si `bar_main_1` trec de 0,85 (fierbinti), iar `bar_east_2` sta sub 0,5 (rece).
- **Boost:** la fiecare 30 de minute simulate apare un boost mock de 15 minute, `bar_main_1` → `bar_east_2`, cu 120 de tinte (10% din capacitatea barului; regula 2 permite cel mult 20%). Boost-ul dispare daca zona tinta e in warning sau critical (regula 1).
- **Tier si alerte:** nu le inventeaza mock-ul. Toate zonele sunt `normal` si `alerts` e gol pana vin citiri pe `POST /api/sensor` (pasul urmator).
- **Metrici:** sunt de umplutura (`exit_rate_ppm` = 0, acceptare fixa 12%). Nu le folositi drept rezultat.

## Decizii

| Ce | Alegerea | De ce |
|---|---|---|
| Ritmul de 2 Hz | program fix (`next_at += 0,5`), nu `sleep(0,5)` dupa fiecare trimitere | altfel fiecare tick intarzie cu timpul de lucru si rata scade sub 2 Hz |
| Serializare | `json.dumps` o data pe tick, acelasi text la toate ecranele | nu serializam starea de N ori |
| Ecran lent | timeout 0,4 s la trimitere, apoi conexiunea e scoasa | un singur client lent (tunel, telefon) nu poate intarzia restul |
| Primul mesaj | trimis la conectare, abia apoi socket-ul intra in lista de broadcast | pagina nu sta goala 0,5 s, iar doua corutine nu scriu niciodata pe acelasi socket |
| Stare in memorie | un obiect `Hub` per aplicatie, atins doar din event loop | fara lock-uri; testele isi fac o aplicatie noua cu `create_app()` |

Codul din `server/` e scris de Claude Code (Claude Opus 5.5) la cererea lui Razvan (Dev C, care a preluat si partea lui Dev D).
