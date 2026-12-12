# Jurnal - MOVE, PLEASE! (Hackstage 2026)

Memoria proiectului. Hook-ul pune ultimele 80 de linii in contextul fiecarui agent, la fiecare prompt.
Format: Done / Decided / Didn't work / Next. Nu stergem intrari vechi; o decizie schimbata = intrare noua.
Fara parole, chei API sau date personale aici.

## Sambata 10:35
Done: setup repo (CLAUDE.md, START.md, docs/BRIEF.md, docs/CRITERIA.md, docs/playbook.md, shared/contracts.md); jurnal docs/LOG.md + hook UserPromptSubmit in .claude/settings.json + sectiunea "Log" in CLAUDE.md
Decided: hook-ul foloseste `tail` (merge cu Git Bash pe Windows, macOS, Linux), ca sa mearga la toata echipa prin git; docs/LOG.md are merge=union in .gitattributes ca sa nu dea conflicte
Next: skill-urile in .claude/skills/, test hook, commit + push, apoi branch-urile dev-a..dev-d

## Sambata 10:59 (Dev C)
Done: vision/tiers.py (TierEngine: z robust mediana/MAD, CUSUM, praguri 3/4/5 pers/m2, histerezis 2 min, Alert doar din template-uri), vision/synthetic.py, teste in vision/tests (40 trec); vision/README.md cu interfata pentru server
Decided: tier-ul il calculeaza serverul, importand vision.tiers (doar NumPy, contractele raman neschimbate); CUSUM cu k=1,5 ca umplerile normale sa nu dea warning; regulile relative (z, CUSUM, presiune) doar de la 2 pers/m2; z cere 2 citiri la rand peste prag
Didn't work: testul CUSUM cu salt de +0,3 pers/m2 - pe ~6% din seed-uri regula z prindea saltul prima; am trecut la +0,25
Next: Dev D: cum apelati TierEngine e in vision/README.md. Dev C: anti-frauda (vision/fraud.py), apoi SensorReading out + fake_sensor pentru integrarea de la 14:00

## Sambata 11:02 (Dev C)
Done: vision/fraud.py (FraudDetector: impossible_travel, too_fast, burst, duplicate, farming; timpi de mers cu Dijkstra pe graful de zone) + vision/tests/test_fraud.py; 55 de teste trec
Decided: anti-frauda pe reguli (motiv lizibil pentru ops si sponsor, merge fara date de antrenare); Isolation Forest ramane optional, dupa CV; codul rotit e camp optional "code" pe claim (contractul nu se schimba)
Next: Dev D: interfata FraudDetector e in vision/README.md. Dev C: SensorReading out + fake_sensor pentru integrarea de la 14:00

## Sambata 11:05 (Dev C)
Done: vision/sensor_out.py (make_reading, validate_reading, SensorSink: POST la /api/sensor, altfel stdout + vision/out/readings.jsonl; SimClock: ts din /api/state) + vision/fake_sensor.py (citiri false cu spike); 73 de teste trec
Decided: fake_sensor trimite source "cv" (tine locul CV-ului); un server mort e reincercat la 10 s, nu la fiecare citire
Didn't work: pe Windows o conexiune refuzata la localhost nu pica instant; fara backoff, fiecare citire pierdea timp pe GET /api/state
Next: Dev D: pentru integrarea de la 14:00 rulati "..\.venv\Scripts\python.exe -m vision.fake_sensor --spike stage_main@60" (detalii in vision/README.md). Dev C: CV pe clipuri

## Sambata 11:18 (Dev C)
Done: CV pe video - vision/cv/ (counter: LWCC DM-Count pe cadre din memorie; geometry: omografie, aria zonei in m2; flow: Farneback, varianta vitezelor, presiune Helbing), vision/run.py (citire la 2 s, --inject-spike-at), vision/calibrate.py, vision/cameras.json (cam_square = piata vazuta de sus, 74 s); 89 de teste trec (3 lente cu modelul real)
Decided: 640 px pentru model (~1,1 s/citire cu decodarea, rezerva fata de 2 s); varianta vitezelor fata de media LOCALA (o procesiune unitara nu e turbulenta); rampa implicita a spike-ului de demo 60 s, ca escaladarea sa fie vizibila (advisory +4 s, warning +8 s, critical +12 s)
Didn't work: rampa de 20 s sarea direct la critical in 4 s (zgomotul CV e mic); o prima rulare a mers cu 3,3 s/citire din cauza unei incarcari externe, cele urmatoare cu 1,1 s
Next: calibrarea cam_square e aproximativa (scara din latimea umerilor); zone_id "exit_e1" e provizoriu pana face Dev A shared/scenarios/saturday.json; criteriul 6 cap-coada cand Dev D are /api/sensor

## Sambata 11:25 (Dev C)
Done: Isolation Forest optional peste regulile anti-frauda (FraudDetector.fit_model, flag "unusual_pattern"); 92 de teste trec
Decided: doar 2 feature-uri (claim-uri in ultima ora, ritm = timp de la accept / timp de mers), contaminare 2%; "unusual_pattern" e doar pentru review in /ops, nu refuza singur recompensa
Didn't work: cu un al 3-lea feature ("minute de la accept", aproape acelasi lucru ca ritmul) si cu date cinstite prea uniforme, fraudulosul de test era prins pe 2-20 din 30 de seed-uri; acum 30/30, cu 1,3% alarme false
Next: Dev D: exemplul din vision/README.md separa flag-urile care refuza claim-ul de "unusual_pattern"

## Sambata 11:45 (Dev C)
Done: repetitie de integrare pentru criteriul 6 fara serverul real: vision/tests/test_integration.py porneste un server-stub HTTP care face exact snippet-ul din vision/README.md (POST /api/sensor -> TierEngine, GET /api/state -> t); fake_sensor si CV-ul pe clip trimit prin HTTP, iar warning-ul apare la server in <= 30 s; 95 de teste trec (4 lente)
Decided: SensorSink: un 4xx de la server (ex. model pydantic diferit de contract) nu mai opreste trimiterea 10 s; citirea refuzata merge in fisier, motivul pe stderr, urmatoarea pleaca normal. Doar server cazut sau 5xx = pauza de 10 s
Didn't work: inainte de fix, o singura citire refuzata (422) trimitea si urmatoarele ~5 citiri bune in fisier, ca la un server mort
Next: Dev D: la integrare, daca apare "[sensor] server refused the reading: 422" in consola senzorului, modelul /api/sensor nu se potriveste cu contractul #3. Dev C: blocat pe saturday.json (zone_id, zone_area_m2 pentru cam_square) si pe /api/sensor pentru criteriul 6 cap-coada

## Sambata 11:50 (Dev C)
Done: vision/README.md, sectiunea "Pentru predare (criteriul 9)": librarii cu versiuni si licente (din metadatele pachetelor), modele pre-antrenate (DM-Count/CSRNet prin lwcc, ShanghaiTech A/B), clipuri Pexels, unelte AI
Decided: nu atingem AI_USAGE.md (nu e in vision/); sectiunea e gata de copiat de cine il tine
Next: Dev C: completeaza in sectiune sursa lui crowd.jpg si ce ai scris/decis tu. Cine tine AI_USAGE.md: copiati sectiunea de acolo

## Sambata 11:53 (Dev C, preia server/ de la Dev D)
Done: server/ pe branch-ul dev-d: FastAPI cu GET /api/state si WS /ws/dashboard (State intreg la conectare, apoi la 0,5 s); State mock determinist in server/mock_state.py (seed 42, viteza 60, 10 zone fictive, un boost mock la 30 min care respecta regulile 1 si 2); server/README.md; 11 teste in server/tests trec; verificat si cu uvicorn real + client websockets (cadenta 0,5 s, log fara erori)
Decided: tier-ul si alertele nu vin din mock, doar din POST /api/sensor (vision.tiers); id-urile zonelor mock sunt cele din vision/ (stage_main, bar_main_1, exit_e1); 2 Hz pe program fix, nu sleep dupa trimitere; un ecran mai lent de 0,4 s e scos din broadcast; in .venv am instalat websockets (uvicorn nu accepta WebSocket fara el) si httpx2 (TestClient)
Next: Dev B: conectati /ops la ws://localhost:8000/ws/dashboard (detalii in server/README.md). Dev C: POST /api/sensor -> TierEngine, ca in vision/README.md

## Sambata 12:03 (Dev C, server/)
Done: POST /api/sensor legat de vision.tiers ca in vision/README.md (pydantic SensorReading = contract #3, 422 la orice altceva; tier -> State.zones[].tier, Alert -> State.alerts); boost-ul mock dispare cand zona tinta e in warning (regula 1); 27 de teste in server/ (inclusiv fake_sensor cu spike contra uvicorn real), 118 cu vision/ rapide. Criteriul 6 cu serverul real: comanda din README (fake_sensor --spike stage_main@60) da warning la 72 s (12 s dupa spike), critical la 78 s, 100/100 citiri ajunse, 0 erori in log
Decided: un TierEngine pe sursa, tier-ul zonei = cel mai sever dintre surse; serverul renumeroteaza id-urile alertelor (fiecare engine incepe de la al_0001); densitatea din citire NU inlocuieste inca valorile mock din State (de decis cand vine simularea); vision/sensor_out.py trimite implicit la 127.0.0.1 in loc de localhost; CORS si pentru http://127.0.0.1:3000
Didn't work: pe Windows, o cerere la http://localhost:8000 dureaza 2,04 s (IPv6 ::1 intai, uvicorn asculta doar pe IPv4), la 127.0.0.1 0,006 s; din cauza asta fake_sensor ramanea in urma cu ~22 s si serverul vedea warning-ul la ~94 s. Cu uvicorn --host :: merge localhost dar pica 127.0.0.1. Separat: la viteza 60, histerezisul de 2 min simulate = 2 s reale, deci dupa critical tier-ul a coborat si a urcat din nou la advisory in ~12 s (comportament din vision/tiers, nu din server)
Next: Dev B: folositi ws://127.0.0.1:8000/ws/dashboard; la tunel: cloudflared tunnel --url http://127.0.0.1:8000 (nemasurat cu cloudflared). Server: /api/ack/{alert_id}, /api/event cu FraudDetector, restul endpoint-urilor din contracts.md

## Sambata 12:22 (Dev C)
Done: merge dev-d -> main (fast-forward), 122 de teste trec (inclusiv cele lente), push pe main. Histerezis cu minim de 10 s reale in vision/tiers (HOLD_REAL_S; tier-ul coboara dupa 120 s simulate SI 10 s reale fara citiri la nivelul lui), teste la viteza 1/10/60/120 + test de palpaire langa pragul de 4/m2; 132 de teste trec. Pe serverul real, spike-ul de demo: warning 72 s, critical 78 s, critical tinut ~16 s, apoi advisory; 2 alerte in loc de 3
Decided: timpul real il ia TierEngine.update din time.monotonic() (serverul nu schimba nimic); replay-urile (teste, fake_sensor/run cu --fast) dau now_real = secunda planificata a citirii, altfel un tier ridicat nu ar mai cobori niciodata in replay
Didn't work: inainte, la viteza 60, critical -> normal -> advisory in 12 s, cu o alerta advisory in plus pe /ops; langa prag (4,2 / 3,8 / 3,8 ...) tier-ul se schimba la fiecare cateva citiri si ops primea o alerta la fiecare urcare
Next: Dev C: fluxul de telefon pe server (POST /api/join, WS /ws/attendee/{id}, POST /api/event cu FraudDetector), apoi /api/ack

## Sambata 12:48 (Dev C, server/)
Done: fluxul de telefon pe server (server/phones.py): POST /api/join, WS /ws/attendee/{id} (hello / boost / boost_end), POST /api/event (accept, decline, claim, checkin, leave) cu FraudDetector; boost-ul mock pleaca automat la telefoanele eligibile; neighbors (timpi de mers) pe zonele mock; 25 de teste noi (regulile 1-5 + cap-coada), 157 trec cu cele lente. Pe uvicorn real cu un telefon simulat: boost la 0,44 s dupa deschiderea paginii, accept + claim ok, /ops vede 121 tinte si claim-ul, log doar cu 200 OK. Separat: commit 40ed866 readuce la LF fisierele pe care scripturile mele le facusera CRLF (21ac7a2, c0da712)
Decided: opt_in explicit la join, implicit false (camp nou, contractul #5 nu il are); age_band fixat la primul join; sub 16 ani nicio oferta tintita; telefonul vede doar o vedere publica a boost-ului cu text dintr-un template neutru (fara reason/procente); ts-ul evenimentelor il pune serverul (anti-frauda); telefoanele fara zona (QR-ul de pe proiector) sunt tratate ca fiind in zona sursa; oferta pleaca doar cu pagina deschisa
Didn't work: Path.write_text din Python pe Windows scrie CRLF; repo-ul e LF, asa ca diff-urile aratau fisiere rescrise integral (ar fi dat conflicte pe fiecare linie cu dev-c). Acum scriu cu bytes / newline="\n"
Next: de hotarat cu Dev B: un camp `accepted` pe Boost, ca accept-ul sa se vada pe /ops (criteriul 4); un buton de boost de test (/api/control) si resetarea serii (limita de 3 oferte); servirea lui /p din FastAPI cand exista exportul din web/; test prin cloudflared pe telefoane reale; apoi /api/ack

## Sambata 13:05 (Dev C, vision/)
Done: numaratoarea CV pe cam_square verificata manual: 124 de capete marcate de mana pe 8 celule din cadrul de la 8 s, comparate cu DM-Count SHA/SHB si CSRNet SHA/SHB la 640 si 1280 px si cu RF-DETR medium (scripturi locale in ..\demo\, in afara repo-ului). count_scale per camera in vision/cameras.json (cam_square 1,34), aplicat in CameraSensor.measure; consola scrie "in zona"; count_in_view -> count_in_zone; vision/tests/test_count_scale.py (6 teste rapide); 111 teste vision/ trec. Commit-uri 8aaba7b + 0624d2b pe dev-d (doar vision/)
Decided: ramanem pe DM-Count SHA la 640 px (0,7 s/citire) cu factor 1,34, nu la 1280 px (corect +0,3%, dar ~2,5 s/citire > 2 s); in zona ~550-650 de oameni, nu 476. Cu factorul, spike la 20 s: warning la 28 s (3,1/m2), critical la 34 s (3,5/m2); advisory nu mai apare separat (pragul de 3/m2 si z + CUSUM cad pe aceeasi citire)
Didn't work: RF-DETR vede 26-46 din 124 (pe tot cadrul 30 la prag 0,25): din unghiul de sus, in grupuri dense, un detector nu ajuta. Cu procesorul incins (frecventa ~62%) o citire CV a urcat de la 1,1 s la ~3,4 s, iar fereastra de demo la 0,2 fps
Next: Dev C: de decis daca vrem advisory vizibil separat in demo (alt start/rampa de spike); in consola vision.run numarul afisat e fara spike, densitatea cu spike (de aliniat). Inainte de demo: laptop in priza, racit

## Sambata 13:07 (Dev C, server/ + shared/)
Done: `accepted` pe Boost si `opt_in` la join trecute in shared/contracts.md (aprobate de Razvan; sectiune noua "Schimbari dupa 10:30"); POST /api/control: `reset` (aceeasi seara de la t = 0: mock, oferte, limitele regulii 3, anti-frauda, tier-uri, alerte; ofertele deschise primesc boost_end, telefoanele raman conectate) si `test_boost` (bar_main_1 -> bar_east_2, raspunde cu waiting_phones; refuzat cand bar_east_2 e in warning); 172 de teste trec. Pe uvicorn real: boost de test pe telefon la 0,22 s de la declansare, /ops (targets, accepted, claimed) = (1,1,0) dupa accept si (1,1,1) dupa claim, reset cu antet cf-ray -> 403
Decided: telefoanele primesc doar boost-uri trimise explicit lor (test acum, balancer mai tarziu, prin Phones.add_phone_boost); boost-urile mock automate raman doar pe /ops. /api/control si /api/sensor refuza cu 403 cererile cu antetele Cloudflare (cf-connecting-ip, cf-ray), ca un jurat sa nu poata da reset din /docs prin tunel; id-urile b_test_NN nu se refolosesc dupa reset
Didn't work: cu boost-urile mock trimise automat pe telefoane, la viteza 60 cele 3 oferte din regula 3 se consumau in primul minut real al demo-ului, iar boost-ul de test n-ar mai fi ajuns la nimeni
Next: merge dev-d -> main; apoi /api/ack. /p se leaga cand Dev B are exportul din web/; de anuntat lui Dev B: accepted pe Boost, opt_in la join, mesajele de pe /ws/attendee si /api/control (server/README.md); test prin cloudflared pe telefoane reale

## Sambata 13:13 (Dev C, server/)
Done: merge dev-d -> main (fast-forward la f3b2611, cu cele 2 commit-uri count_scale din vision/ facute in paralel pe dev-d), 172 de teste trec pe main, push. POST /api/ack/{alert_id}: needs_ack -> false pe alerta din State, idempotent ("already"), 404 pentru id necunoscut sau dinainte de reset, 403 prin tunel; 7 teste noi, 179 trec cu cele lente
Decided: ack-ul nu schimba contractul #6 (foloseste needs_ack existent); ack-ul NU coboara tier-ul si nu deschide circuit breaker-ul (regula 1): le dau senzorii, nu click-ul; nimic automat spre public dupa ack
Next: de anuntat lui Dev B: needs_ack devine false dupa ack (server/README.md). Server: /p cand Dev B are exportul din web/; test prin cloudflared pe telefoane reale; restul din /api/control (play, pauza, viteza, scenariu, balancer) cand vine simularea lui Dev A
## Sambata 13:40 (Dev C, vision/)
Done: mod replay pentru demo: vision.run --record (citirile + .meta.json) si --replay [--loop] (aceleasi citiri la server, fara model si fara video, ts nou din State.t); vision/replays/cam_square_spike.jsonl (64 citiri) si cam_square_calm.jsonl (37, o bucla); numarul "in zona" din consola include spike-ul (e cel trimis); rampa implicita a spike-ului 60 -> 105 s; teste noi in vision/tests/test_replay.py + replay prin HTTP in test_integration.py; 119 teste vision/ trec. ..\demo\show.py --replay (local) reda video + citiri sincron la ~50 fps
Decided: rampa 105 s: pe calm + spike offline (start 14..32 s) arata toate 4 nivelurile in 8/10 cazuri, warning <= 16 s dupa spike (criteriul 6); cu start la 20 s: advisory 30 s (2,99/m2), warning 32 s (3,25), critical 50 s (3,94); inregistrarea reala a dat exact aceleasi secunde
Didn't work: advisory tine o singura citire (2 s) la orice rampa; rampele de 60 s sar peste advisory, cele de 120-150 s des la fel
Next: in demo, porniti impreuna show.py --replay si vision.run --replay cu acelasi fisier
## 2026-12-12 - Dev A simulation and hard rules
Done: added vectorized deterministic NumPy simulation and State output in `sim/run.py`, safety constrained boost planning in `sim/balancer.py`, and `tests/test_hard_rules.py` for hard rules 1-4 plus State schema and determinism. The repository did not yet contain `shared/scenarios/saturday.json`, so the runner supplies a fictional built-in Saturday map without changing shared contracts or scenario files. Added AI usage disclosure in `AI_USAGE.md`.
Decided: model the demo with a compact zone graph and seeded agent-index arrays; preserve 10% of source attendees outside boost targeting and enforce route, age, opt-in, notification count, and spacing checks at the balancer API.
Didn't work: after retrying outside the sandbox, Python 3.15 starts, but `pytest` and NumPy are not installed (`No module named pytest`; `No module named numpy`). The 60-minute timing/peak comparison and tests therefore remain unverified. `git diff --check` passes.
Next: install the project's Python 3.12 and NumPy/pytest dependencies, then run `pytest -q` and `python -m sim.run --scenario saturday --minutes 60`; confirm the balancer ON peak is lower than OFF.

## 2026-12-12 - Target rate-limit eligibility fix
Done: made `select_targets` explicitly require opt-in, fewer than three previous timestamps, and at least 1,800 seconds since each previous timestamp. Selection no longer mutates notification history; the caller records timestamps when it actually sends a notification. `py -3 -m pytest -q` passes (7 tests).
Didn't work: requested 60-minute simulation completes in about 5 seconds, but reports identical peak density: OFF 1.9054, ON 1.9054. This run generated no boosts, so the earlier simulation success criterion remains unmet.
Next: investigate Saturday scenario dynamics and balancer activation so ON reduces peak density.

## 2026-12-12 - Saturday surge and accepted boost movement
Done: traced the unchanged peak to two issues: the synthetic arrivals' reset-to-stage behavior did not create a net crowd surge, and `plan_boosts` mistakenly capped the total people targeted to the number of cold zones. Replaced that cap with capacity/20%-bounded allocations; added a deterministic headliner transfer surge, opt-in and age arrays, target IDs with notification history, seeded 45% acceptance, and accepted agents' target-zone/current-zone movement. `py -3 -m pytest -q` passes (7 tests). The requested 60-minute run reports OFF peak 2.7115 vs ON peak 2.2437 people/m² and moved_total 20,040.
Decided: each boost wave targets at most 20% of the hot zone and splits targets across safe cold zones; seeded acceptance makes realized movement measurable while preserving deterministic paired runs.
Next: retain the ON/OFF comparison as a regression check when refining the scenario.

## Sambata 16:57 (Dev C, integrator)
Done: main = dev-d (fast-forward la 1b9b8e2: /api/ack + replay din vision/) + merge origin/dev-ab-sim-web (724322c: sim/, shared/scenarios/saturday.json, tests/test_hard_rules.py, web/ cu /ops, /p, /sponsor si exportul static web/out/) in e88b809; fara conflicte; 195 de teste trec (tests/ + server/tests + vision/tests, cu cele lente), push pe main
Decided: merge --no-ff pentru sim/web, ca sa se vada in istoric ce a intrat de la Dev A/B
Didn't work: nimic; grija la CRLF a fost inutila aici: toate blob-urile de pe dev-ab-sim-web sunt LF, iar shared/contracts.md nu era atins pe branch-ul lor
Next: integrarea pe main: serverul ruleaza sim/ (mock ca fallback), id-uri de zone aliniate la saturday.json, boost-urile balancer-ului pe telefoane, /p din web/out

## Sambata 17:20 (Dev C, integrator: server/ + vision/)
Done: serverul ruleaza simularea lui Dev A: server/sim_evening.py cheama sim.run.simulate() o data (seara intreaga ~20 s, cache in server/.cache/ dupa hash-ul sim/*.py + scenariu) si o reda la 2 Hz, viteza 60; mock-ul ramane fallback (MP_STATE=mock, sau automat daca sim/ pica); MP_BALANCER=off = seara fara balancer. Zonele serverului si ale mock-ului vin din shared/scenarios/saturday.json (server/evening.py), cu timpi de mers WALK_PATHS cat timp scenariul are neighbors goale; /api/sensor da 422 pe zone necunoscute. Boost-urile balancer-ului ajung pe telefoane prin Phones.add_phone_boost (Hub.tick, la starts_t). /p servit din web/out (plus /_next); /ops si /sponsor nu sunt montate pe :8000. vision: cam_square -> stage_east (cameras.json + cele 2 replay-uri), fake_sensor implicit stage_main,bar_east. Teste noi: server/tests/test_sim_evening.py (19); testele vechi ale serverului ruleaza pe mock (server/tests/conftest.py), cu id-urile din saturday.json
Decided: camera pe stage_east = tinta cea mai des aleasa de balancer (73 din 168 de boost-uri), deci un val vazut de camera opreste vizibil boost-urile spre ea (regula 1); boost-ul de test stage_main -> food_court_a (nu zona camerei, ca butonul de demo sa nu fie blocat); tier = cel mai sever dintre simulare si senzori; ceasul ramane cel din contract (20:00), simularea numara de la 18:00; seara e calculata inainte sa fie redata, deci camera nu schimba multimea simulata (regula 1 e aplicata de server la boost-uri si telefoane)
Didn't work: atributul Hub.run (rularea simularii) ascundea metoda Hub.run() si lifespan-ul cadea (TypeError) -> redenumit sim_run. Masurat pe uvicorn real: primul boost al balancer-ului pe un telefon simulat la 14,4 s dupa reset, accept + claim fara flag-uri, /ops vede tintele 5115 + 1; replay-ul cam_square_spike pe server: advisory 30 s, warning 32 s (criteriul 6: 12 s dupa spike), apoi warning DIN NOU la 62 s (a coborat intre timp) si critical abia la 94 s, nu la 50 s ca offline: la viteza 60 citirile vin la 120 s simulate distanta si ferestrele din vision/tiers se comporta altfel
Next: Dev B: /p din web/out nu vorbeste inca protocolul serverului (lista in server/README.md, sectiunea "/p"); zoneMeta din web/src/lib/mock.ts are bar_east_2 in loc de bar_east. Dev A: neighbors in saturday.json; ceasul 18:00 vs 20:00; un pas sim.step(tiers) daca vrem ca senzorii sa schimbe balancer-ul. Dev C: dinamica tier-urilor pe replay la viteza 60. Integrator: la urmatorul merge din dev-ab-sim-web, conflicte posibile doar in web/ (nu am atins sim/ sau web/)

## Sambata 17:35 (Dev C, integrator)
Done: pasii de pornire pe laptop (server + /ops live) in server/README.md, sectiunea "Pornire pe laptop"; verificati: uvicorn porneste din cache in <1 s ("State from sim (balancer on)"), npm ci in web/ (1 min 24 s), next dev cu NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000 compileaza /ops in 9 s, iar URL-ul WebSocket e in bundle; suita completa: 214 teste trec (4 min 9 s)
Decided: pasii raman in server/README.md, nu doar in chat, ca sa-i gaseasca oricine porneste demo-ul
Didn't work: conexiunea live din browser nu am vazut-o (fara browser aici); pagina randata pe server arata "Mock state · awaiting WebSocket" pana se conecteaza clientul, ceea ce e normal
Next: Razvan: porneste dupa pasii din README si confirma pastila "Live · WebSocket" pe /ops; Dev B: /p (lista din server/README.md) si zoneMeta bar_east_2 -> bar_east

## Sambata 17:49 (Dev C, integrator, in web/ la cererea lui Razvan)
Done: /p (web/src/app/p/page.tsx) vorbeste protocolul serverului: adresa din location (merge si prin tunel), grupa de varsta + "Yes, send offers"/"No thanks" explicit -> POST /api/join (opt_in, zone_id din ?zone=), join din nou la fiecare reconectare, socket doar pentru hello/boost/boost_end, accept/decline/claim prin POST /api/event (codul rotit in `code`), ora din expires_clock; export static refacut (web/out, fara NEXT_PUBLIC_WS_URL). Test in Edge headless (Playwright, script local) pe uvicorn: 13/13 pasi ok (boost balancer 13,6 s dupa join, boost de test in 0,08 s, accept + claim vazute pe /ops, reload, No thanks/Turn on, <16, boost_end la warning)
Decided: aspectul paginii ramane al lui Dev B, se schimba doar fluxul; promotiile din /sponsor (localStorage) raman locale pe card; grupa de varsta nu are valoare implicita (altfel primul join ar bloca "18+", regula 4)
Didn't work: singura eroare din consola e /favicon.ico 404 (exportul nu are favicon), inofensiva
Next: punctele 2-5 (bar_east, /ops, peak with/without, ceas 18:00); test prin cloudflared pe un telefon real

## Sambata 17:52 (Dev C, integrator, in web/)
Done: web/src/lib/mock.ts: bar_east_2 -> bar_east (zoneMeta si mockState); zoneMeta are acum exact cele 6 id-uri din saturday.json, deci East Bar apare pe harta din /ops; export refacut
Next: punctul 3 (/ops: densitati, lei, vizite, cost recompense)

## Sambata 17:58 (Dev C, integrator: server/ + web/)
Done: /ops: "Verified visits" -> "Vizite (simulate)", reward spend in lei (era ₺). reward_cost_lei = suma claim-uri x reward.value_lei: serverul inlocuieste metrica simularii (1 leu pe persoana mutata) cu boost-urile balancer-ului pornite pana la t (5 lei fiecare), plus claim-urile telefoanelor la valoarea boost-ului (15 lei la cel de test; inainte 3 lei fix pe vizita); mock-ul la fel (15 lei). 2 teste noi; 89 de teste server trec; export refacut
Decided: verificat densitatile: serverul le reda corect, dar simularea e statica dupa t = 4530 (76 s reale dupa reset): balancer-ul umple fiecare zona rece exact pana la pragul de 0,5 (de aici 50% · 1,00/m2) si se opreste, iar saturday.json nu mai are evenimente dupa valul 600-1800; fara balancer totul se opreste la t = 1800
Next: Dev A: mai multe evenimente in saturday.json, ca seara sa se miste tot timpul; punctele 4-5

## Sambata 18:08 (Dev C, integrator: server/ + web/ + anunt in shared/)
Done: comparatia with/without de pe /ops e live si aliniata cu Dev A. 3.8 era un numar scris de mana in web/src/app/ops/page.tsx (panoul WITHOUT), iar 2.2 era metrics.peak_density al serii cu balancer, rotunjit la o zecimala. Dev A masoara (LOG "Saturday surge", `python -m sim.run`, seed 42) OFF 2.7115 si ON 2.2437 oameni/m2, aceleasi la 60 de minute si la toata seara. Serverul incarca acum si seara fara balancer (cache, sub 1 s) si trimite metrics.peak_density_without la acelasi t; /ops arata ambele cu 2 zecimale. Verificat in Edge headless pe un build de test: t=1260 2.14/1.76, de la t=3660 2.71/2.24, egal cu sim.run. 3 teste noi, 92 server trec
Decided: metrica e cea mai mare densitate medie de zona (oameni in zona / area_m2) vazuta pana la t, in oricare zona, nu densitate locala; mock-ul trimite null (/ops arata "–"); anuntat in shared/contracts.md, "Schimbari dupa 10:30"; build-urile web le fac intr-o copie din scratchpad, ca sa nu ating web/.next al lui `next dev`
Next: punctul 5 (ceasul 18:00)

## Sambata 18:15 (Dev C, integrator: server/ + web/ + anunt in shared/)
Done: punctul 5: ceasul porneste la 18:00 cand t = 0, ca in sim/run.py (server/evening.py START_CLOCK_S); teste, README, exemplul din shared/contracts.md (t 8460 -> "20:21", anuntat in "Schimbari dupa 10:30") si mock.ts actualizate; test nou: ceasul serverului = ceasul simularii. 93 de teste server trec. Verificat in Edge headless: /ops arata 18:02, 18:22, 19:02; pe telefon „Until 18:15”; testul /p trece din nou, 13/13. Export refacut
Didn't work: suita completa (sim + server + vision) nu a mai rulat dupa punctele 3-5 (oprita, Razvan pleca); au rulat doar testele din server/
Next (ce a ramas din lista): 1) suita completa: `..\.venv\Scripts\python.exe -m pytest -q sim server vision` (~4-5 min). 2) uvicorn-ul pornit de Razvan pe :8000 la 17:34 ruleaza codul vechi: trebuie repornit ca sa se vada lei/vizite, peak_density_without si ceasul de 18:00 (`next dev` de pe :3000 se reincarca singur). 3) Am rulat `npm run build` direct in web/ de 3 ori in timp ce `next dev` folosea web/.next. La verificare, /ops raspundea 200, dar daca apar erori pe :3000, reporniti `npm run dev`; build-urile urmatoare le-am facut intr-o copie din scratchpad. 4) Testul /p prin cloudflared pe un telefon real (nu e instalat pe laptop). 5) /favicon.ico da 404 (exportul nu are favicon, inofensiv). 6) Dev A: mai multe evenimente in saturday.json, ca seara sa nu mai stea dupa t = 4530

## Sambata 19:05 (Dev C, integrator: server/)
Done: restul listei de la 18:15. 1) Suita completa trece: 220 de teste (tests/ 8, server/ 93, vision/ 119). Comanda notata la 18:15 era gresita: testele simularii sunt in tests/, la radacina, nu in sim/; corect e `..\.venv\Scripts\python.exe -m pytest -q tests server vision`, acum si in server/README.md. 2) Serverele lui Razvan de pe :8000/:3000 erau deja oprite, deci la urmatoarea pornire ruleaza codul nou. 3) Am verificat pornirea din README cap-coada (uvicorn :8000 + `npm run dev` :3000 + Edge headless): pastila "Live · WebSocket", ceasul avanseaza (18:02 -> 18:05), reluarea camerei pe stage_east da warning dupa 35 s si alerta pe /ops. Riscul notat s-a confirmat: dupa primul 404, /ops si /_next/static dadeau 404, din cauza fisierelor ramase in web/.next de la build-urile mele. Am sters web/.next (cache gitignored); pe cache curat, 3 incarcari fara erori. Remedierea e in README. 4) /favicon.ico pe server raspunde 204, nu 404: testul /p pe :8000 trece 14/14, fara erori in consola. Am oprit tot ce am pornit
Decided: favicon-ul pe :3000 (/ops, doar local) ramane 404. Un icon in web/ ar cere /icon.svg la radacina, iar serverul serveste doar /p si /_next, deci telefoanele ar primi un 404 nou
Didn't work: testul prin cloudflared nu se poate face: cloudflared nu e instalat pe laptop
Next: Razvan: cloudflared (`winget install --id Cloudflare.cloudflared`), apoi `cloudflared tunnel --url http://127.0.0.1:8000` si /p de pe un telefon real (iPhone: sunet dupa primul tap, flash). Dev A: mai multe evenimente in saturday.json, ca seara sa nu stea pe loc dupa t = 4530

## Sambata 19:15 (Dev C, integrator: server/ + web/)
Done: /ops si /sponsor se servesc acum din FastAPI pe :8000, din exportul static, ca /p. Adresa serverului se ia din location, intr-un singur loc (web/src/lib/server.ts, folosit de /p, /ops si /sponsor): wss cand pagina e pe https; NEXT_PUBLIC_WS_URL ramane doar pentru `next dev` pe :3000. Un singur quick tunnel spre :8000 acopera /ops si /p. Prin tunel, /ops e doar de vizualizat: nu are butoane, iar /api/control, /api/sensor si /api/ack raspund 403 la cererile cu antete Cloudflare. Bucla de demo (MP_LOOP, pornita implicit): seara simulata reia de la 18:00 la ultima schimbare + 600 s simulate, adica pe saturday.json la t = 6020, o data la ~100 s reale. Telefoanele isi pastreaza istoricul din regula 3 intre bucle (Phones.new_loop); reset-ul manual il sterge in continuare. 102 teste server (11 noi), tests/ 8 trec. In Edge headless pe uvicorn, cu antetele cf-ray/cf-connecting-ip pe toate cererile (inclusiv WebSocket): /ops "Live · WebSocket" pe ws://127.0.0.1:8000/ws/dashboard, reset si ack 403, /sponsor se incarca, seara reia singura dupa 98 s reale (19:40 -> 18:00) si merge mai departe, fara erori in consola; /p 14/14
Decided: bucla nu sterge regula 3 pe telefoane (aceiasi oameni, aceeasi seara reala), dar sterge tier-urile si alertele, ca la reset (cu t inapoi la 0, motoarele ar vedea timpul mergand inapoi). Prag absolut >= 4/m2 -> warning din prima citire, deci camera reface tier-ul in <= 2 s, inainte de primele boost-uri (t = 850, ~14 s reale). Nicio redirectionare pe "/": URL-urile sunt /ops/ si /p/
Didn't work: tunelul real nu e testat (cloudflared nu e instalat), deci nici wss pe https; testat doar cu antetele Cloudflare simulate
Next: Razvan: `winget install --id Cloudflare.cloudflared`, apoi comenzile din server/README.md, "Prin tunel". CLAUDE.md (sectiunea Tech) inca spune ca /ops si /sponsor raman pe :3000; de actualizat de cine tine fisierul. Dev A: evenimente in saturday.json (bucla se muta singura la sfarsitul serii)

## Sambata 19:32 (Dev C, integrator: server/)
Done: la cererea lui Razvan: reset-ul sterge si zona telefoanelor. Dupa un claim, telefonul ramanea in zona tinta si test_boost nu-l mai atingea. test_boost pleaca acum spre food_court_a din toate celelalte zone (from_zones), deci ajunge la toate telefoanele deschise care nu sunt deja acolo, cu regulile 3 (30 s reale, maxim 3) si 4 neschimbate. Regula 1 pe drum: un telefon nu primeste oferta daca drumul cel mai scurt spre tinta trece printr-o zona in warning (Phones.routes, Dijkstra pe neighbors; stage_east -> bar_east -> food_court_a). 106 teste server (4 noi). Live pe un server de test (:8001): test_boost ajunge la un telefon fara zona si la unul din stage_east; dupa claim, telefonul e sarit (e in food_court_a); dupa reset il atinge din nou; /p 14/14 in Edge. Serverul lui Razvan de pe :8000 nu l-am atins
Decided: doar reset-ul sterge zona, nu si bucla de demo (cerut doar reset); drumul ocoleste nimic: daca drumul cel mai scurt trece printr-o zona in warning, telefonul nu primeste oferta (mai sigur decat un ocol)
Next: Razvan: reporneste uvicorn-ul de pe :8000 ca sa intre schimbarea (cloudflared nu trebuie repornit)

## Sambata 19:42 (Dev C, integrator: server/)
Done: modul demo MP_DEMO_AUTO (pornit implicit), cerut de Razvan, ca sa nu fie nevoie de cineva la laptop. Fiecare telefon deschis, cu "Yes" si 16+, primeste singur o oferta de test personala (b_auto_NNN, "2 la 1 la limonada" la Food Court A, 45 s reale) la ~15 s reale dupa ce se conecteaza, apoi la fiecare ~60 s cat timp e eligibil. Trec prin aceleasi verificari: regula 3 (maxim 3, 30 s, socotind si balancer-ul si test_boost), regula 4, zona tinta sarita, regula 1 pe tinta si pe drum. Dupa reset, schema reincepe de la 15 s. Reparat pe parcurs, dupa testul live: (1) o oferta nu mai pleaca la un telefon daca mai are sub 10 minute simulate (MIN_LEFT_S). O oferta a balancer-ului primita la 44,0 s si inchisa la 44,5 s consuma una din cele 3. (2) Ofertele demo se fac dupa ce runda a trimis ofertele ei (in tick, dupa plan). Inainte, o oferta demo creata in aceeasi runda cu una a balancer-ului astepta netrimisa 30 s si ajungea cu 15 s ramase din 45. 114 teste server (9 noi). Live pe un server de test (:8001), 150 s fara nicio actiune: telefonul 16-17 din stage_east a primit oferte la 15,5 / 75,5 / 135,5 s; cel din food_court_a, cel <16 si cel cu "No" nimic. In Edge, cardul apare singur dupa 15,6 s, fara erori in consola
Decided: ceasul de 15/60 s e real (time.monotonic), nu simulat: nu depinde de viteza, de bucla sau de reset. Oferta poarta for_attendee intern, scos din State si din ce vede telefonul, deci nu ajunge la alte telefoane si /ops nu vede id-ul. Ofertele balancer-ului merg mai departe la telefoanele fara zona, intre ~14 si ~75 s din fiecare bucla
Didn't work: o oferta deschisa cand bucla reia seara (la ~100 s) se inchide mai devreme (boost_end); n-am mutat ofertele peste bucla, pentru ca anti-frauda ar vedea timpul mergand inapoi
Next: Razvan: reporneste uvicorn pe :8000 (nu si cloudflared)

## Sambata 20:08 (Dev C, integrator)
Done: verificat tot istoricul git pentru predare (35 de commit-uri, toate branch-urile, si origin): niciun fisier .env, .pem sau .key si niciun fisier cu secret/credential/token/password in nume, in niciun commit; niciun format de cheie (sk-, sk-ant-, AKIA, ghp_, github_pat_, xox, AIza, JWT, PRIVATE KEY) in liniile adaugate, nici in web/out sau package-lock; nicio atribuire key/token/secret/password; cuvintele apar doar in regulile din CLAUDE.md/CRITERIA.md. .gitignore are .env si .env.*. In istoric se vad doar numele si emailurile autorilor commit-urilor, ca la orice repo git. README.md nou in radacina (ce e, ce merge cu cifrele de pe /ops, simulat vs real, pornire, structura, echipa pe roluri, unelte AI cu trimitere la vision/README.md si AI_USAGE.md, link de demo temporar)
Decided: in README, instalarea minima pentru demo (server + numpy + scikit-learn); camera pe video cere vision/requirements.txt. Fara nume in README, doar roluri. Suita completa nu am rulat-o acum, ca sa nu incarc laptopul care tine demo-ul live
Next: Razvan: linkul de tunel din README se schimba la o noua pornire a lui cloudflared

## Sambata 20:20 (Dev C, integrator)
Done: README.md imbunatatit. Doua capturi in docs/img/, facute cu Edge headless de pe serverul care ruleaza (:8000), fara sa-l opresc: ops.png (1440×900, la 19:00, 2,71 / 2,24) si phone.png (390×844 la 2×, cardul unei oferte venite singura). Fraza de problema cu sursa (Beach, Please! 2026, ziua 3, sambata: 155.000 de participanti; Zile si Nopti, 12 iulie 2026, verificat pe pagina). Sectiunile noi "Cine plateste" si "AI/ML in produs". Regula 3: "30 de minute simulate (30 s reale in demo, la viteza 60x)"
Decided: in "AI/ML in produs" scriu doar ce e in cod si unde ruleaza. DM-Count ruleaza in produs (vision/cv/counter.py); tier-urile sunt statistica robusta, nu ML; balancer-ul din sim/ e pe reguli (praguri 0,85/0,75/0,5, 20%, trasee sigure, acceptare 45% cu seed), fara EWMA si fara prognoza, desi planul le pomenea. Fara cifre inventate la "Cine plateste" (doar 5 lei/vizita din simulare)
Didn't work: Isolation Forest e implementat si testat (vision/fraud.py), dar serverul nu-l antreneaza in timpul serii (fit_model nu e apelat), deci in demo anti-frauda merge doar pe reguli; scris asa in README. Telefonul de captura a intrat pe serverul live ca un participant anonim (18+, da) si nu a acceptat nimic
Next: daca vrem Isolation Forest activ pe server: un apel periodic la fit_model in hub (cere repornirea serverului)
