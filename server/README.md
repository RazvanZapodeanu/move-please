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
| `POST /api/sensor` | `SensorReading` (contract #3) → `vision.tiers` → `State.zones[].tier` si `State.alerts`; raspunde `{"tier": ...}`. Doar de pe laptop |
| `POST /api/join` | participant nou din QR (sau acelasi, la reload) |
| `WS /ws/attendee/{id}` | ofertele unui telefon: `hello`, apoi `boost` si `boost_end` |
| `POST /api/event` | `accept`, `decline`, `claim`, `checkin`, `leave` (contract #5), verificate de `FraudDetector` |
| `POST /api/control` | `{"action": "reset"}` sau `{"action": "test_boost"}`. Doar de pe laptop |
| `POST /api/ack/{alert_id}` | ops confirma o alerta: `needs_ack` devine `false`. Doar de pe laptop |

**Pentru Dev B:** `ws://127.0.0.1:8000/ws/dashboard` (de ce nu `localhost`: mai jos), fiecare mesaj e un `State` intreg (JSON text), nu o diferenta. Serverul nu asteapta nimic de la pagina. Daca pagina e prea lenta (> 0,4 s la un mesaj) sau conexiunea pica, serverul o uita: pagina trebuie sa se reconecteze singura. CORS e deschis pentru `http://localhost:3000` si `http://127.0.0.1:3000`, ca `/ops` sa poata face `fetch` pe `/api/state`.

## Starea e mock (pana e gata simularea lui Dev A)

`server/mock_state.py`: o seara determinista (seed 42), viteza 60 (4 ore in 4 minute), `t = 0` la 20:00.
- **Zone:** 10 zone fictive (regula 7), cu id-urile pe care le folosesc deja `vision/` (`stage_main`, `bar_main_1`, `exit_e1`). Cand Dev A pune `shared/scenarios/saturday.json`, id-urile trebuie aliniate.
- **Incarcare:** fiecare zona urmeaza o curba sinusoidala plus zgomot mic. `stage_main` si `bar_main_1` trec de 0,85 (fierbinti), iar `bar_east_2` sta sub 0,5 (rece).
- **Boost:** la fiecare 30 de minute simulate apare un boost mock de 15 minute, `bar_main_1` → `bar_east_2`, cu 120 de tinte (10% din capacitatea barului; regula 2 permite cel mult 20%), 14 acceptari si 12 claim-uri pana la final. Boost-ul dispare daca zona tinta e in warning sau critical (regula 1). E pentru multimea simulata si **nu ajunge pe telefoane** (vezi mai jos de ce).
- **Cai de mers:** `PATHS` da timpii de mers intre zone (`neighbors` din contractul #1), pentru anti-frauda.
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

## Telefonul: join, oferte, accept, claim

Pentru Dev B (pagina `/p`), in ordine:

1. **Join.** Telefonul isi genereaza un id anonim (`a_` + litere si cifre, max 64 de caractere) si trimite `POST /api/join`:

   ```json
   {"attendee_id": "a_7f3c", "age_band": "18+", "opt_in": true, "zone_id": null}
   ```

   - Fara `"opt_in": true`, telefonul nu primeste nicio oferta (regula 3). Pagina il trimite doar dupa un „Da” explicit.
   - `opt_in` si corpul de join sunt in `shared/contracts.md` (#5) din 12:55.
   - `zone_id` vine din QR, daca QR-ul numeste o zona. Telefoanele fara zona (QR-ul de pe proiector) sunt tratate ca fiind in zona fierbinte, ca juratii sa primeasca boost-ul in demo.
   - Un join repetat cu acelasi id (reload) e permis. `age_band` ramane cel de la primul join, ca sa nu poata fi relaxat pentru alcool (regula 4); `opt_in` se poate schimba oricand.
2. **Socket.** Telefonul deschide `WS /ws/attendee/{id}`. Fara join, handshake-ul e refuzat. Mesajele vin de la server, telefonul nu trimite nimic pe socket:
   - `{"type": "hello", "t", "clock", "offers": [...]}` imediat. Contine ofertele inca deschise (cu `"accepted": true/false`), ca un reload sa le arate din nou.
   - `{"type": "boost", "boost": {...}}` cand pleaca o oferta, cu campurile `id, type, to_zone, to_zone_name, reward {label, value_lei}, expires_t, expires_clock, text`. **Nu** contine `reason`, procente sau tinte (regula 5); `text` e un singur template neutru: „2 la 1 la limonada la Bar est. Valabil pana la 20:15.”
   - `{"type": "boost_end", "boost_id", "text": "Oferta s-a incheiat."}` cand oferta expira sau zona tinta intra in warning (regula 1).
3. **Evenimente.** `POST /api/event` cu `{"attendee_id", "type", "boost_id"}`; la `checkin` si `leave` e nevoie de `zone_id`; la claim, optional, `code`. Raspunsul e `{"ok": true, "flags": [...]}` sau `{"ok": false, "reason": ...}`. Motivele de refuz: `not_offered`, `ended`, `not_accepted`, `not_verified` (anti-frauda, cu `flags`), `full`, `zone_required`, `boost_required`.

**De unde vin ofertele.** Telefoanele primesc doar boost-urile trimise explicit lor: boost-ul de test din `POST /api/control` acum, balancer-ul mai tarziu (prin `Phones.add_phone_boost`). Boost-urile mock automate raman doar pe `/ops`: la viteza 60 vin la 30 s reale, iar pe telefoane ar consuma cele 3 oferte din regula 3 in primul minut al demo-ului. Asa, prezentatorul alege momentul.

Ce verifica serverul:

| Regula | Unde |
|---|---|
| 1. nimeni spre o zona in warning | boost-ul dispare din `State`, telefoanele primesc `boost_end`, accept-ul da `ended` |
| 2. max 20% din oamenii zonei | tintele boost-ului + telefoanele ≤ 20% din `count` in zonele sursa |
| 3. max 3 oferte pe seara, la 30 min, doar opt-in | `Phones.eligible`; oferta pleaca doar cu pagina deschisa |
| 4. fara alcool sub 18, nimic personalizat sub 16 | sub 16 ani nu primesc **nicio** oferta tintita (citirea stricta a lui „fara personalizare”) |
| 5. text neutru | template-ul de mai sus; testul cauta cuvinte ca pericol, aglomer, alert, % |

- **`ts` il pune serverul** (timpul simularii), iar cel trimis de telefon e ignorat. Telefonul nu stie timpul simularii, iar un `ts` ales de client ar lasa un trisor sa-si falsifice timpii de mers.
- **Anti-frauda:** `FraudDetector` din `vision/` vede toate evenimentele valide. Flag-urile din reguli refuza claim-ul; `unusual_pattern` doar marcheaza (modelul nu e antrenat inca, `fit_model` nu e apelat). Zonele mock au acum `neighbors` (timpi de mers), deci `too_fast` merge: de la `bar_main_1` la `bar_east_2` sunt 180 s pe jos, deci un claim mai devreme de 90 s simulate (1,5 s reale la viteza 60) e refuzat. In demo: accept, cateva secunde, apoi claim.
- **Ce vede /ops:** telefoanele se aduna in `State` la `targets` (oferte trimise), `accepted` (camp nou pe Boost, in contractul #4 din 12:55) si la `claimed`, `moved_total`, `sponsor_visits`, `reward_cost_lei` (claim-uri verificate). Un accept se vede deci pe `/ops` la urmatorul tick (≤ 0,5 s), cum cere criteriul 4.

## POST /api/control (doar de pe laptop)

| Corp | Ce face | Raspuns |
|---|---|---|
| `{"action": "test_boost"}` | un boost `bar_main_1` → `bar_east_2`, 15 min simulate, fara alcool, pentru telefoanele deschise; pleaca la urmatorul tick (≤ 0,5 s) | `{"ok": true, "boost_id": "b_test_01", "waiting_phones": 3}` sau `{"ok": false, "reason": "target_blocked"}` cand `bar_east_2` e in warning (regula 1) |
| `{"action": "reset"}` | aceeasi seara de la `t = 0` (seed 42): seara mock, ofertele, limitele din regula 3, istoricul anti-frauda, tier-urile si alertele. Ofertele deschise primesc `boost_end`; telefoanele raman intrate si conectate, nimeni nu scaneaza din nou | `{"ok": true, "t": 0, "clock": "20:00"}` |

- `waiting_phones` = cate telefoane deschise o pot primi acum. **Regula 3 ramane dura:** un telefon care a primit o oferta in ultimele 30 de minute simulate (30 s reale la viteza 60) sau care a primit deja 3 nu o primeste. Pentru demo: reset, juratii intra, apoi boost de test.
- Dupa reset, `t` din `State` coboara la 0: graficele din `/ops` trebuie sa suporte un `t` care scade.
- Id-urile boost-urilor de test (`b_test_01`, `b_test_02`, ...) nu se refolosesc dupa reset, ca pagina telefonului sa nu confunde o oferta noua cu una veche.
- **Doar de pe laptop:** quick tunnel-ul expune tot `:8000` (inclusiv `/docs`, cu butoane), deci un jurat ar putea apasa reset sau trimite citiri false. `/api/control` si `/api/sensor` refuza cu 403 cererile care au antetele puse de Cloudflare (`cf-connecting-ip`, `cf-ray`). Nu verificam `x-forwarded-for`, pentru ca il pune si un proxy Next.js de pe laptop. E testat cu antetele simulate, nu prin cloudflared real.
- **Masurat pe uvicorn real** cu un telefon simulat (HTTP + WebSocket pe 127.0.0.1): reset, join, boost de test, iar oferta a ajuns pe telefon la **0,22 s** de la declansare (criteriul 4 cere ≤ 5 s). Dupa accept, `/ops` a aratat `(targets, accepted, claimed)` = (1, 1, 0), iar dupa claim (1, 1, 1). Un reset cu antet `cf-ray` a primit 403. In log nu au fost erori. Nu e testat inca prin cloudflared si nici pe un telefon real.

## POST /api/ack/{alert_id} (doar de pe laptop)

Fara corp. Raspunde `{"ok": true, "alert_id": "al_0001", "already": false}`; un id necunoscut (sau dintr-o seara de dinainte de reset) da 404.

- **Ce schimba:** doar `needs_ack` devine `false` pe alerta din `State.alerts`, la urmatorul tick (≤ 0,5 s). Contractul #6 nu se schimba: `needs_ack` inseamna deja „asteapta confirmare”.
- **Ce nu schimba:** tier-ul si circuit breaker-ul (regula 1). Le dau senzorii, nu click-ul. Dupa ack, zona in warning ramane blocata pentru boost-uri (test: `test_ack_does_not_open_the_circuit_breaker`).
- **Idempotent:** un al doilea click raspunde `"already": true`, nu cu o eroare. La fel pentru o alerta advisory, care nu cere confirmare.
- **Nimic automat spre public** dupa ack (playbook: la critical, ops confirma actiunile; regula 5).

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
