# server/: FastAPI, REST + WebSockets (Dev D)

Din radacina repo-ului:

```
..\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
..\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000
..\.venv\Scripts\python.exe -m pytest server/ -q
```

Toate testele repo-ului (simularea are testele in `tests/`, la radacina; `sim/` nu are teste), ~4,5 min: `..\.venv\Scripts\python.exe -m pytest -q tests server vision`.

Comutatoare (variabile de mediu, citite la pornire; in PowerShell: `$env:MP_STATE="mock"` inainte de uvicorn, `Remove-Item Env:MP_STATE` ca sa revii):

| Variabila | Valori | Ce face |
|---|---|---|
| `MP_STATE` | `sim` (implicit), `mock` | de unde vine `State`: simularea din `sim/` sau mock-ul din `server/mock_state.py` |
| `MP_BALANCER` | `on` (implicit), `off` | balancer-ul simularii; `off` = seara „fara noi”, pentru comparatie |
| `MP_DEMO_AUTO` | `on` (implicit), `off` | oferte automate pe telefoane, fara nimeni la laptop (vezi „Mod demo”) |
| `MP_LOOP` | `on` (implicit), `off` | seara simulata reia singura de la 18:00 cand nu se mai misca nimic (vezi „Bucla de demo”); `off` = se opreste la ultimul pas |

Prima pornire cu simularea dureaza ~20 s (calculul serii, o singura data); urmatoarele, sub o secunda (cache in `server/.cache/`). In consola apare `State from sim (balancer on)` sau, la fallback, `State from mock`.

## Prin tunel: /ops pe alt laptop, /p pe telefoane

Un singur quick tunnel spre `:8000` acopera `/ops`, `/sponsor` si `/p`: serverul le serveste din exportul static (`web/out`), iar paginile isi iau adresa serverului din bara de adrese (`wss://` cand pagina e pe `https://`). Nu e nevoie de `npm run dev`.

O singura data, instalarea (apoi deschide o fereastra PowerShell noua, ca sa vada comanda):

```
winget install --id Cloudflare.cloudflared
```

Fereastra 1, in radacina repo-ului (serverul):

```
..\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Fereastra 2 (tunelul):

```
cloudflared tunnel --url http://127.0.0.1:8000
```

In consola lui cloudflared apare un URL `https://<cuvinte-la-intamplare>.trycloudflare.com`. Pe celalalt laptop deschide `https://...trycloudflare.com/ops/`, iar telefoanele intra pe `https://...trycloudflare.com/p/` (QR-ul). URL-ul se schimba la fiecare pornire a lui cloudflared. `/ops` prin tunel e doar de vizualizat: butoanele de scenariu nu apar, iar `/api/control` (reset, test_boost), `/api/sensor` si `/api/ack` raspund 403 la tot ce vine prin Cloudflare (dupa antetele `cf-ray` si `cf-connecting-ip`), deci reset-ul si camera merg doar de pe laptopul cu serverul. Atentie: oricine are URL-ul vede `/ops` (tier-uri si alerte incluse) cat timp merge tunelul.

### Mod demo: oferte automate (`MP_DEMO_AUTO`, pornit implicit)

Fiecare telefon care intra pe `/p`, raspunde „Yes, send offers” si are 16+ primeste singur oferta de test („2 la 1 la limonada” la Food Court A) la ~15 s reale dupa ce pagina s-a conectat, apoi inca una la fiecare ~60 s, cat timp e eligibil. Fiecare oferta e a lui (`b_auto_NNN`): nu ajunge si la alte telefoane, iar pe `/ops` apare fara id-ul telefonului. Oferta ramane deschisa 45 de minute simulate (45 s reale), timp in care o poate accepta si confirma. Regulile raman toate:
- maxim 3 oferte pe seara si minim 30 s reale intre ele, socotind si test_boost-ul (regula 3);
- nimic sub 16 ani si nimic fara „Yes” (regulile 3 si 4);
- telefoanele deja in Food Court sunt sarite;
- nimic cat timp Food Court e in warning si nimic pentru cine ar trece printr-o zona in warning (regula 1).

Dupa 3 oferte, telefonul nu mai primeste nimic pana la un reset; dupa reset, prima oferta vine iar la ~15 s. Ceasul de 15 s si 60 s e real si nu depinde de viteza, de bucla sau de reset. Cine raspunde „No thanks” si apoi „Turn on” asteapta iar 15 s. Cu `MP_DEMO_AUTO=off`, ofertele pleaca doar din balancer si din `test_boost`. In consola: `Demo offers (MP_DEMO_AUTO): on, ...`.

**In modul demo, ofertele demo si de test au prioritate pe telefoane.** Inainte, cand un jurat deschidea `/p`, primea in prima jumatate de secunda o oferta a balancer-ului: seara are mereu boost-uri active. Oferta aceea consuma una din cele 3 si pornea pauza de 30 s din regula 3, asa ca boost-ul de test apasat cateva secunde mai tarziu nu mai ajungea (`waiting_phones` 0). Acum, in modul demo, boost-urile balancer-ului ajung pe un telefon doar unde nu poate ajunge o oferta demo: cand telefonul e deja la Food Court, tinta ofertelor demo, de obicei dupa ce a revendicat una (`Phones.demo_first`). Prima oferta a fiecarui telefon vine din calea demo: boost-ul de test, daca operatorul il apasa primul, altfel oferta automata de la ~15 s. Regulile nu se schimba: maxim 3 oferte pe telefon, la minim 30 s reale distanta. Balancer-ul muta in continuare multimea simulata si se vede pe `/ops`. Cu `MP_DEMO_AUTO=off` (festival real), ofertele balancer-ului ajung pe telefoane ca inainte. Un boost de test apasat la mai putin de 30 s dupa o oferta demo asteapta in continuare, din cauza regulii 3.

## Pornire pe laptop: server + /ops live (dezvoltare, cu `npm run dev`)

Doua ferestre PowerShell. Prima, in radacina repo-ului (`move-please`):

```
..\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Asteapta `State from sim (balancer on)` si `Uvicorn running on http://127.0.0.1:8000`. Prima data dureaza ~20 s, pentru ca se calculeaza seara.

A doua, in `move-please\web`:

```
npm ci
$env:NEXT_PUBLIC_WS_URL = "ws://127.0.0.1:8000"
npm run dev
```

`npm ci` e nevoie doar o data (instaleaza din `package-lock.json`). Variabila trebuie setata in aceeasi fereastra, inainte de `npm run dev`, pentru ca Next.js o pune in pagina la compilare. Deschide `http://localhost:3000/ops`: pastila din dreapta sus trebuie sa arate „Live · WebSocket”, iar ora sa avanseze (un minut simulat pe secunda). Optional, intr-o a treia fereastra, in radacina: `..\.venv\Scripts\python.exe -m vision.run --replay vision\replays\cam_square_spike.jsonl` (camera pe `stage_east`: advisory, apoi warning cu alerta pe `/ops`). Ca sa reiei seara de la 18:00: `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/control -ContentType "application/json" -Body '{"action":"reset"}'`.

**Daca `/ops` merge o data si apoi da 404** (pagina si fisierele din `/_next/static/...`): in `web/.next` au ramas fisiere de la un `npm run build` rulat in `web/` cat timp mergea `npm run dev`, pentru ca amandoua folosesc acelasi folder. Opreste `npm run dev` (Ctrl+C), sterge cache-ul cu `Remove-Item -Recurse -Force .next` (in `web`) si porneste din nou `npm run dev`. Pe viitor: `npm run build` doar cu `npm run dev` oprit.

## Ce merge acum

| Endpoint | Ce face |
|---|---|
| `GET /api/state` | ultimul `State` (contract #2) |
| `WS /ws/dashboard` | un `State` imediat la conectare, apoi cate unul la 0,5 s (2 Hz) |
| `POST /api/sensor` | `SensorReading` (contract #3) → `vision.tiers` → `State.zones[].tier` si `State.alerts`; raspunde `{"tier": ...}`; 422 pentru o zona care nu e in `saturday.json`. Doar de pe laptop |
| `POST /api/join` | participant nou din QR (sau acelasi, la reload) |
| `WS /ws/attendee/{id}` | ofertele unui telefon: `hello`, apoi `boost` si `boost_end` |
| `POST /api/event` | `accept`, `decline`, `claim`, `checkin`, `leave` (contract #5), verificate de `FraudDetector` |
| `POST /api/control` | `{"action": "reset"}` sau `{"action": "test_boost"}`. Doar de pe laptop |
| `GET /api/control` | `{"local": true, "actions": ["reset", "test_boost"]}` de pe laptop, `{"local": false, "actions": []}` prin tunel: `/ops` arata butoanele de scenariu doar cand e `true` |
| `POST /api/ack/{alert_id}` | ops confirma o alerta: `needs_ack` devine `false`. Doar de pe laptop |
| `GET /p`, `/ops`, `/sponsor` | paginile din exportul static `web/out` (`index.html` + `/_next/static/...`); `/ops` si `/sponsor` doar citesc `/ws/dashboard` |

**Pentru Dev B:** `ws://127.0.0.1:8000/ws/dashboard` (de ce nu `localhost`: mai jos), fiecare mesaj e un `State` intreg (JSON text), nu o diferenta. Serverul nu asteapta nimic de la pagina. Daca pagina e prea lenta (> 0,4 s la un mesaj) sau conexiunea pica, serverul o uita: pagina trebuie sa se reconecteze singura. CORS e deschis pentru `http://localhost:3000` si `http://127.0.0.1:3000`, ca `/ops` sa poata face `fetch` pe `/api/state`.

## Starea vine din simulare (`sim/`), cu mock ca fallback

`server/sim_evening.py` ruleaza `sim.run.simulate()` (Dev A) pentru seara din `shared/scenarios/saturday.json`: 31.000 de agenti, pasi de 10 s, seed 42.
- **Calculata o data, redata la 2 Hz.** `simulate()` calculeaza toata seara intr-un apel (~20 s cu balancer-ul, sub 1 s fara). Serverul o tine in memorie si o reda la viteza 60: un tick = 30 s simulate, deci seara de 9 ore tine 9 minute. La final, `t` se opreste la ultimul pas. Rezultatul e in `server/.cache/` (are propriul `.gitignore`), cu cheia = hash-ul fisierelor `sim/*.py` + scenariu + comutatorul de balancer: orice schimbare in `sim/` sau in scenariu recalculeaza seara.
- **Ceasul:** `t = 0` e 18:00, ca in simulare (`sim/run.py`). Si mock-ul, si textele de pe telefon (`Valabil pana la ...`) folosesc acelasi ceas. Seara are 3240 de pasi de 10 s, deci se termina la `t = 32400`, la 03:00.
- **Tier:** cel mai sever dintre tier-ul simularii (din densitate, pragurile 3/4/5) si cel de la senzori (`vision.tiers`). Pe seara de sambata cu balancer, simularea ramane sub 3/m² (varf 2,88), deci in practica tier-ul vine de la camera. Fara balancer (`MP_BALANCER=off`), Main Stage trece de 3/m² (advisory) ~64 de minute.
- **Boost-urile balancer-ului** ajung pe telefoane: la fiecare tick, `Hub.tick` da boost-urile care au inceput (`starts_t`) lui `Phones.add_phone_boost`. De acolo merg ca boost-ul de test: in `State` cat timp sunt active si zona tinta e sub warning (regula 1), oferite telefoanelor deschise cu regulile 2-5. In simulare un agent care accepta pleaca imediat si e numarat la `claimed`, asa ca `accepted` = `claimed` pentru partea simulata. Dupa un reset, aceleasi boost-uri primesc id-uri noi (`b_85_1_r2`), ca la `b_test_NN`.
- **`peak_density` / `peak_density_without`:** cea mai mare densitate medie de zona (oameni / `area_m2`) vazuta pana la `t`, in oricare zona, in seara aratata si in aceeasi seara fara balancer, la acelasi `t`. Serverul o calculeaza o data, langa cealalta (cache, sub 1 s), iar cu `MP_BALANCER=off` cele doua sunt egale. La final ies 2,88 cu balancer si 3,46 fara, adica exact ce printeaza `python -m sim.run`.
- **`reward_cost_lei`** = suma, pe boost-uri, de claim-uri × `reward.value_lei`: pentru partea simulata, boost-urile balancer-ului pornite pana la `t` (5 lei fiecare); pentru telefoane, claim-urile verificate, la valoarea recompensei boost-ului (15 lei la boost-ul de test). Metrica simularii numara 1 leu pe persoana mutata, oricat ar valora recompensa, asa ca serverul o inlocuieste. `sponsor_visits` ramane `moved_total` din simulare plus claim-urile telefoanelor; pe `/ops` apare ca „Vizite (simulate)”.
- **Seara se misca pana la 03:00.** `saturday.json` are 15 valuri `transfer_surge`, intre 18:10 si 03:00: Main Stage de 4 ori, East Stage de 3 ori, food court de 3 ori, bar de 2 ori, chill garden de 2 ori, lounge-ul sponsorului o data. Mai are un eveniment `wander`: la fiecare pas, 8 agenti se muta intr-o zona aleasa dupa capacitate (oameni care se plimba intre concerte). Zonele se schimba la fiecare pas pana la 03:00, iar balancer-ul porneste boost-uri in fiecare ora (1262 in total). Inainte, singurul eveniment era valul de la 18:10, iar seara statea pe loc dupa ~72 s reale.
- **Bucla de demo (`MP_LOOP`, pornita implicit):** seara reia singura de la `t` = 0 (18:00) cand se opreste, ca `/ops` sa nu ramana inghetat. Momentul reluarii e ultima schimbare din seara (o zona isi schimba numarul sau se termina un boost) plus 600 s simulate (10 s reale) pentru imaginea finala, dar nu mai tarziu de sfarsitul serii. `saturday.json` se misca pana la capat, deci bucla vine la sfarsitul serii: `t` = 32400 (03:00), dupa ~9 minute reale (in consola: `State from sim (balancer on, loop at t = 32400)`). La o reluare, ofertele deschise se inchid, dar raman doua lucruri. Telefoanele isi pastreaza istoricul din regula 3: sunt aceiasi oameni, in aceeasi seara reala (maxim 3 oferte la 30 de minute simulate distanta, peste toate buclele). Raman si tier-urile si alertele senzorilor (regula 1): camera se uita la un loc real, care nu se goleste cand seara simulata o ia de la capat. Ceasul motoarelor de tier se muta inapoi cu lungimea buclei (`TierEngine.shift`), deci citirile de dupa bucla vin dupa cele vechi. O citire stampilata chiar inainte de bucla e mutata si ea inapoi. Reset-ul manual sterge tot: istoricul telefoanelor, tier-urile si alertele (operatorul porneste demo-ul de la zero).
- **Regula 1 cap-coada:** serverul ruleaza simularea live, pas cu pas (`sim.run.Evening`, 3 pasi de 10 s la fiecare tick), si ii da tier-urile senzorilor. Balancer-ul ia fiecare zona la tier-ul mai sever dintre densitatea simulata si camera, deci nu planifica niciun boost spre sau prin o zona in warning, iar multimea simulata nu mai e trimisa acolo. Fara citiri de la senzori, pasii sunt exact cei din `python -m sim.run` (seed 42). Serverul mai verifica de doua ori: cand porneste un boost al balancer-ului (`Hub.tick`) si cand trimite o oferta unui telefon (`Hub._send_phone`). O oferta oprita la trimitere nu consuma din cele 3 ale telefonului. Un boost deja pornit, a carui tinta trece in warning, dispare din `State` si de pe telefoane.
- **Masurat pe uvicorn real:** dupa reset, primul boost al balancer-ului (`stage_main` → `stage_east`) a ajuns pe un telefon simulat (opt-in, fara zona) la **14,4 s** reale (`t` = 870; primul boost pleaca la `t` = 860); accept si claim fara flag-uri; `/ops` a vazut tintele 5115 + 1 (pe scenariul de dinainte, cu un singur val). Cu replay-ul camerei pe `stage_east`, boost-urile spre `stage_east` au disparut, iar cele spre `food_court_a`, `chill_garden`, `sponsor_lounge` au ramas.

**Fallback: mock-ul** (`server/mock_state.py`), cu `MP_STATE=mock` sau automat daca `sim/` nu se poate rula (eroarea apare in consola). Aceleasi 6 zone din `saturday.json`; fiecare zona urmeaza o curba sinusoidala plus zgomot mic (`stage_main` si `bar_east` fierbinti, `food_court_a` rece), cu un boost mock `bar_east` → `food_court_a` la fiecare 30 de minute simulate, doar pe `/ops`. Metricile mock sunt de umplutura.

**Zone si cai de mers:** serverul citeste zonele direct din `saturday.json` (nu prin `sim/`, ca fallback-ul sa mearga si cu `sim/` stricat). `neighbors` sunt goale in scenariu, asa ca serverul pune `WALK_PATHS` din `server/evening.py` (timpi de mers inventati, toate zonele reci la ≤ 5 min de `stage_main`), necesari pentru anti-frauda. Cand Dev A pune `neighbors` in scenariu, au prioritate.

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
- **Zone necunoscute:** o citire pe o zona care nu e in `saturday.json` primeste 422 (de exemplu un `zone_id` vechi in `vision/cameras.json`); senzorul scrie motivul si trimite mai departe.
- **Ce nu face inca:** densitatea si presiunea din citire nu inlocuiesc valorile simularii din `State.zones`. Camera vede un punct aglomerat din zona, simularea da media zonei, asa ca pe harta o zona poate fi in warning cu densitatea medie ~1/m².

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
   - `{"type": "boost", "boost": {...}}` cand pleaca o oferta, cu campurile `id, type, to_zone, to_zone_name, reward {label, value_lei}, expires_t, expires_clock, text`. **Nu** contine `reason`, procente sau tinte (regula 5); `text` e un singur template neutru: „Festival bonus la East Stage. Valabil pana la 18:29.”
   - `{"type": "boost_end", "boost_id", "text": "Oferta s-a incheiat."}` cand oferta expira sau zona tinta intra in warning (regula 1).
3. **Evenimente.** `POST /api/event` cu `{"attendee_id", "type", "boost_id"}`; la `checkin` si `leave` e nevoie de `zone_id`; la claim, optional, `code`. Raspunsul e `{"ok": true, "flags": [...]}` sau `{"ok": false, "reason": ...}`. Motivele de refuz: `not_offered`, `ended`, `not_accepted`, `not_verified` (anti-frauda, cu `flags`), `full`, `zone_required`, `boost_required`.

**De unde vin ofertele.** Telefoanele primesc doar boost-urile trimise explicit lor prin `Phones.add_phone_boost`: boost-urile balancer-ului din simulare si boost-ul de test din `POST /api/control`. Boost-urile mock raman doar pe `/ops`.

**Atentie (regula 3):** balancer-ul actioneaza toata seara, de la `t` = 860 (~14 s reale dupa reset) pana la 03:00. Cu `MP_DEMO_AUTO=off`, un telefon deschis primeste prima oferta a balancer-ului la ~14 s si, daca nu a revendicat-o, inca una dupa cel putin 30 de minute simulate (30 s reale), cel mult 3 pe seara, peste toate buclele. In modul demo, ofertele demo si de test vin primele (vezi „Mod demo”). Dupa un claim, telefonul e considerat in zona tinta si primeste oferte doar din zona aceea. Un telefon care si-a folosit cele 3 oferte nu mai primeste nimic pana la un reset.

Ce verifica serverul:

| Regula | Unde |
|---|---|
| 1. nimeni spre o zona in warning | boost-ul dispare din `State`, telefoanele primesc `boost_end`, accept-ul da `ended` |
| 2. max 20% din oamenii zonei | tintele boost-ului + telefoanele ≤ 20% din `count` in zonele sursa |
| 3. max 3 oferte pe seara, la 30 min, doar opt-in | `Phones.eligible`; oferta pleaca doar cu pagina deschisa |
| 4. fara alcool sub 18, nimic personalizat sub 16 | sub 16 ani nu primesc **nicio** oferta tintita (citirea stricta a lui „fara personalizare”) |
| 5. text neutru | template-ul de mai sus; testul cauta cuvinte ca pericol, aglomer, alert, % |

- **`ts` il pune serverul** (timpul simularii), iar cel trimis de telefon e ignorat. Telefonul nu stie timpul simularii, iar un `ts` ales de client ar lasa un trisor sa-si falsifice timpii de mers.
- **Anti-frauda:** `FraudDetector` din `vision/` vede toate evenimentele valide. Flag-urile din reguli refuza claim-ul; `unusual_pattern` (Isolation Forest) doar marcheaza: claim-ul e platit, iar serverul scrie in log `anti-fraud: claim by ... marked unusual_pattern`. Modelul e activ de la primul claim al fiecarei seri: porneste antrenat pe 2000 de claim-uri cinstite sintetice (`vision.fraud.synthetic_model`, o data pe proces, ~1 s la pornire, plus importul scikit-learn), iar la fiecare 10 claim-uri reale (`REFIT_EVERY`) `Hub.refit_fraud` il reantreneaza pe cele sintetice plus cele reale, intr-un fir (`asyncio.to_thread`), fara sa opreasca tick-ul. Fara scikit-learn, serverul merge doar cu regulile (avertisment in consola). Zonele au `neighbors` (timpi de mers, `WALK_PATHS`), deci `too_fast` merge: de la `stage_main` la `food_court_a` (boost-ul de test) sunt 150 s pe jos, deci un claim mai devreme de 75 s simulate (1,25 s reale la viteza 60) e refuzat. In demo: accept, cateva secunde, apoi claim.
- **Ce vede /ops:** telefoanele se aduna in `State` la `targets` (oferte trimise), `accepted` (camp nou pe Boost, in contractul #4 din 12:55) si la `claimed`, `moved_total`, `sponsor_visits`, `reward_cost_lei` (claim-uri verificate; la costul recompenselor se adauga `reward.value_lei` al boost-ului). Un accept se vede deci pe `/ops` la urmatorul tick (≤ 0,5 s), cum cere criteriul 4.

## POST /api/control (doar de pe laptop)

**Butoanele de pe `/ops`.** Pe laptopul cu serverul, in capul paginii `/ops` apar doua butoane: **Trimite oferta de test** (`test_boost`) si **Reset** (cere confirmare). Sub ele apare raspunsul serverului, de exemplu „Oferta b_test_02 trimisa: 1 telefon o primeste acum” sau „Seara reia de la 18:00”. Pagina intreaba intai `GET /api/control`. Prin tunel raspunsul e `local: false` si butoanele nu apar. Nu e un 403, ca in consola browser-ului juratilor sa nu apara erori. Actiunile insele raman 403 prin tunel, deci serverul decide, nu pagina. Testat in Edge headless pe :8001: pe laptop, oferta de test a ajuns pe un `/p` deschis, Reset cu confirmare a dus ceasul la 18:00, iar Reset anulat n-a schimbat nimic. Cu antetele Cloudflare, butoanele lipsesc, GET-ul raspunde `local: false`, POST-ul 403 si consola nu are erori.

| Corp | Ce face | Raspuns |
|---|---|---|
| `{"action": "test_boost"}` | un boost spre `food_court_a`, 15 min simulate, fara alcool, pentru toate telefoanele deschise care nu sunt deja in `food_court_a` (`from_zones` = toate celelalte zone; regulile 3 si 4 raman: opt-in, 16+, maxim 3 oferte, la 30 de minute simulate = 30 s reale distanta). Nu-l primeste nici un telefon al carui drum cel mai scurt spre Food Court trece printr-o zona in warning (regula 1: de exemplu `stage_east` → `bar_east` → `food_court_a`). Pleaca la urmatorul tick (≤ 0,5 s). Tinta nu e zona camerei (`stage_east`), ca o alerta de la camera sa nu blocheze butonul de demo | `{"ok": true, "boost_id": "b_test_01", "waiting_phones": 3}` sau `{"ok": false, "reason": "target_blocked"}` cand `food_court_a` e in warning (regula 1) |
| `{"action": "reset"}` | aceeasi seara de la `t = 0` (seed 42): seara (simularea nu se recalculeaza), ofertele, limitele din regula 3, istoricul anti-frauda, tier-urile, alertele si zona telefoanelor (dupa un claim, telefonul ramane in zona tinta pana la reset; dupa reset e din nou „zona necunoscuta”, ca la QR-ul fara `?zone=`). Ofertele deschise primesc `boost_end`; telefoanele raman intrate si conectate, nimeni nu scaneaza din nou | `{"ok": true, "t": 0, "clock": "18:00"}` |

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

## /p: pagina telefonului din `web/out`

Serverul monteaza `web/out/p`, `web/out/ops` si `web/out/sponsor` la `/p`, `/ops`, `/sponsor`, iar `web/out/_next` la `/_next` (scripturile si CSS-ul), daca exista; altfel scrie un avertisment si porneste fara ele. Un singur quick tunnel spre `:8000` acopera deci toate paginile, `/api/join`, `/api/event`, `/ws/attendee` si `/ws/dashboard`.

**Cum vorbeste `/p` cu serverul** (`web/src/app/p/page.tsx`, refacuta pe 12 dec, 17:50):
1. **Adresa serverului** e originea paginii (`location`): `http(s)://host` pentru `POST`, `ws(s)://host` pentru socket. Acelasi export merge deci pe `127.0.0.1:8000` si prin orice URL de quick tunnel (`https` → `wss`). Doar sub `next dev` (portul 3000), unde in spate nu e serverul, foloseste `NEXT_PUBLIC_WS_URL` (implicit `ws://127.0.0.1:8000`). Exportul se construieste **fara** variabila: `npm run build` intr-o fereastra in care nu ai setat-o.
2. **Join:** pagina cere grupa de varsta (fara valoare implicita) si un „Yes, send offers” / „No thanks” explicit, apoi trimite `POST /api/join` cu `opt_in` si `zone_id` din QR (`/p/?zone=stage_main`; o zona necunoscuta devine `null`). Alegerea se tine in `localStorage`, deci un reload reintra singur. Pagina face din nou join la fiecare reconectare (si dupa un restart al serverului). Grupa de varsta ramane cea de la primul join (regula 4). Ofertele se pot opri sau porni oricand („Turn off” / „Turn on”).
3. **Socket-ul** doar primeste: `hello` (reafiseaza oferta deschisa), `boost` (card nou, flash, sunet dupa primul tap) si `boost_end` (cardul dispare, apare „Oferta s-a incheiat.”).
4. **Deciziile** pleaca prin `POST /api/event`: `accept`, `decline`, `claim` (cu codul rotit in `code`). Refuzurile serverului apar ca text neutru pe card (de exemplu, pentru `ended`: „This offer has ended.”).
5. **Ora** de pe card e `expires_clock`, iar locul e `to_zone_name`.

**Testat** cu Edge headless (Playwright, script local in afara repo-ului) pe exportul servit de uvicorn: boost-ul balancer-ului ajunge la 13,6 s dupa join (`t` = 870); boost-ul de test ajunge in 0,08 s; accept, apoi claim dupa 2 s, iar `/ops` vede (1, 1, 1); reload-ul reintra singur; „No thanks” nu primeste nimic, iar dupa „Turn on” primeste oferta deschisa; „<16” nu primeste nimic; warning pe zona tinta → `boost_end` si cardul dispare. In consola singura eroare e `/favicon.ico` 404 (exportul nu are favicon). **Testat si pe un telefon real, prin tunelul cloudflared** (Razvan, sambata la 19:20): oferta primita, accept, confirm visit, vizita vazuta pe `/ops`. Modelul telefonului nu e notat, deci iOS Safari ramane de confirmat separat.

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
