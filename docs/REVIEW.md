# Review juriu - MOVE, PLEASE! (Hackstage 2026)

> **Cum s-a facut:** review independent dupa skill-ul `jury-review`, pe `docs/CRITERIA.md`, o singura tura, fara reparatii. L-a facut un subagent care nu a avut istoricul discutiei, doar rolul (juriu strict + dev paranoic), criteriile si README-ul. Dovezile (loguri, capturi, scripturi) sunt pe laptopul de demo, intr-un folder temporar, nu in repo. Serverul live de pe :8000 si tunelul nu au fost atinse: spre ele s-au trimis doar GET.
>
> **Verificat dupa review, in cod si in loguri (integrator):** bucla de demo goleste `engines`, `tiers` si `alerts` (`server/main.py:227-230`). In `rule1_replay.log`, dupa bucla (T=108-115 s), apar 1 -> 5 boost-uri spre `stage_east`, in advisory, pana revine warning-ul la T=115,8 s. Harta e colorata dupa tier (`web/src/app/ops/page.tsx:90`, `:100`). `AI_USAGE.md` nu pomeneste Claude Code. `vision/README.md:179` si `:184` au inca „de completat”.

- **Data:** 2026-12-12, ~22:45-23:30.
- **Commit verificat:** `2a36ea8` (main, `git rev-parse --short HEAD`), clona curata (`git clone`, doar fisierele din commit) in `C:\Users\razva\AppData\Local\Temp\claude\s\017663034636\scratchpad\review\move-please`.
- **Ce am rulat:**
  - pasii din README, literal, intr-un venv nou (`py -3.12 -m venv ..\.venv`, `pip install -r server\requirements.txt numpy==2.5.4 scikit-learn==1.10.0`, uvicorn). **Abatere:** serverul meu pe portul **8002**, nu 8000, pentru ca pe 8000 ruleaza demo-ul live;
  - pytest: comanda din README in venv-ul nou, apoi pe bucati;
  - `python -m sim.run`, plus un script de verificare pe simulare (`sim_probe.py`);
  - Edge headless (Playwright): `/ops` (cadre WS pe secunda, culori, erori de consola), `/p` pe 2 profile emulate (iPhone 13, Pixel 7), `/sponsor`;
  - CV-ul real pe clipul de test (venv-ul echipei, are torch/lwcc) spre serverul meu, plus replay-ul inregistrat;
  - doua demo-uri de 4 minute la rand, fara restart, pe serverul meu;
  - scanare de secrete pe tot istoricul git;
  - spre `:8000` si spre tunelul public doar GET (inclusiv WebSocket-ul de citire al lui `/ops`). Toate POST-urile au mers doar la serverele pornite de mine (8002, 8003).
- **Fisierele cu dovezi** (loguri, capturi, scripturi) sunt in `C:\Users\razva\AppData\Local\Temp\claude\s\017663034636\scratchpad\review\`. Mai jos le numesc doar dupa nume.

## Verdict pe criterii

| Criteriu | Verdict | Dovada | Ce trebuie reparat |
|---|---|---|---|
| 1. Pornire din README, pe un laptop nou | **PASS** (cu deduceri) | Clona curata + venv nou: `py -3.12 -m venv ..\.venv` (20 s, Python 3.12.7). `pip install ...` a terminat cu exit 0 in 100 s (`pip_install.log`). uvicorn pe :8002 a scris `Uvicorn running` dupa 43 s: a calculat seara cu balancer in 18,5 s si pe cea fara in 1,1 s (`server8002.err.log`). `GET /ops/` 200, `/p/` 200, `/api/state` 200. **Dar** pasul „Teste” din README pica in mediul facut de README: `pytest -q tests server vision` -> `Interrupted: 7 errors during collection`, `ModuleNotFoundError: No module named 'requests'` / `'cv2'`, exit 2, 0 teste rulate (`pytest_fresh_readme.log`). | Pasul de teste sa instaleze si `requests` (si sa spuna ca `vision/` cere `vision\requirements.txt`) sau sa ruleze `-m "not slow"` cu ce e instalat. Lipsesc: pasul `git clone` (URL-ul repo-ului), faptul ca si replay-ul cere cv2+requests (`vision/run.py:22`, deci tot torch), si de unde se ia clipul (`vision/cameras.json` -> `../../crowd_vids/...`, in afara repo-ului). Venv-ul in `..\.venv`, in afara repo-ului, e neobisnuit si poate amesteca proiecte. `/` raspunde 404. |
| 2. Harta live: toate zonele, colorate dupa incarcare, >= 2 actualizari/s | **FAIL** | `ops_check.py` pe :8002: 6/6 zone din `saturday.json` pe harta. WS `/ws/dashboard`: **1,98 Hz** pe 12 s (pauze intre cadre 0,44-0,58 s), **2,001 Hz** pe 481 s in demo, iar prin tunel 2,005 Hz. 0 erori de consola. Partea cu actualizarea trece. **Culoarea insa e a tier-ului, nu a incarcarii:** toate cele 6 poligoane au `fill=#79e5b3` (verde, tier normal), desi Main stage e la 100-108% si restul la 45-54%. Incarcarea schimba doar `fill-opacity`, de la 0,227 la 0,33 (`web/src/app/ops/page.tsx:100` `fill={status.color}`, iar `:90` `aria-label="Festival map colored by zone alert tier"`). Capturi: `ops_8002_a.png` si `ops_tunnel.png` (demo-ul live, prin tunel: Main stage la 108%, 56.235 de oameni, tot verde „Normal”). | Culoare pe o scala de incarcare (de exemplu <50% verde, 50-85% galben, >85% rosu, cu legenda), iar tier-ul pe contur sau iconita. Acum, pe seara de sambata, harta e uniform verde toata seara. |
| 3. Efect masurabil cu seed 42, ambele cifre pe ecran | **PASS** | `python -m sim.run` in clona: `balancer=OFF peak_density=2.7115`, `balancer=ON peak_density=2.2504`. `/ops` arata `WITHOUT 2.71` si `WITH BALANCER 2.25` (`ops_8002_a.png`, si prin tunel). Ambele varfuri sunt in `stage_main` (`sim_probe.py`). | Cifrele finale apar abia de la t >= 1800 (~30 s din fiecare bucla de ~97 s). Inainte, `/ops` arata valori egale sau mai mici (la 18:07: 1,46 / 1,46). Pentru juriu, un panou fix cu rezultatul serii intregi. Vezi si intrebarea 1: varful „fara” e sub pragul advisory (3/m²). |
| 4. Telefon real: iPhone + Android din QR prin tunel, boost in <= 5 s, accept, /ops se actualizeaza | **FAIL** (nedovedit + risc confirmat) | Aici nu am telefoane fizice. Nici in repo nu exista vreo dovada: LOG 17:49 si 19:15 spun „Netestat: prin cloudflared si pe un iPhone real”, iar `docs/img/phone.png` (780×1688) e o captura Edge headless (LOG 20:20), desi README o prezinta ca „/p pe un telefon”. **Proxy** (`phone_check.log`): 2 profile emulate pe Edge/Chromium (nu Safari/WebKit). Boost de test: cadrul WS a ajuns in 0,34-0,35 s, cardul s-a vazut in 0,85 s si 1,32 s. Dupa accept, `/api/state`: `('b_test_01', targets 2, accepted 2, claimed 0)`. Prin tunel: `/p/` 200, `/ops` pe `wss://` la 2 Hz. **Risc masurat** in demo-ul de 4 minute (`demo_twice.stdout`): butonul de boost apasat la 20 s dupa reset -> `waiting_phones: 0` si **boost-ul nu a ajuns pe niciun telefon** in nicio rulare. Telefoanele primisera la ~11 s oferta balancer-ului, iar regula 3 (30 s) le blocheaza pana dupa ce boost-ul de test (15 s) expira. | Test real pe iPhone (Safari) si Android (Chrome) prin tunel, filmat, cu ora declansarii si a sosirii. Un flux de demo in care boost-ul declansat nu se loveste de regula 3: de exemplu fara oferte automate/balancer pe telefoane cat timp juriul testeaza, sau boost-ul de test trimis primul. README sa nu mai spuna „pe un telefon” la o captura din emulator. |
| 5. Testele regulilor 1-4 trec, inclusiv zona in warning pe drum | **PASS** | Venv nou: `pytest -q tests` -> **16 passed in 6.39s**. `pytest -q server --ignore=server/tests/test_sensor.py` -> **105 passed in 40.76s** (fisierul ignorat nu se importa fara `requests`). Venv-ul echipei (are torch, cv2, requests), rulat in clona mea cu clipul si `crowd.jpg` puse langa ea: `pytest -q tests server vision` -> **256 passed in 137.12s**, 0 skipped (`pytest_team_full.log`). Cazul „warning pe drum”: `tests/test_hard_rules.py:28` `test_routes_cannot_enter_or_cross_warning_zone` si `server/tests/test_phones.py:196` `test_test_boost_never_walks_anyone_through_a_zone_in_warning`. | Testele verifica functii ajutatoare (`route_is_safe`, `plan_boosts`, `select_targets`), nu ce iese din simulare. Iesirea reala incalca „split across several cold zones” in 175 din 191 de valuri si muta oameni simulati intr-o zona in warning (vezi bug-urile 2 si 4). De adaugat teste pe `simulate()` si pe server, cap-coada. |
| 6. Safety: citiri valide la ~2 s pe clip; spike-ul injectat da warning in /ops | **FAIL** | CV live pe clip (`cv_check.log`, `ops_cv_warning.png`): 40/40 citiri `posted`, 0 respinse, deci valide. **Ritmul insa a fost de 3,18 s in medie (2,77-3,49 s), nu ~2 s**, pe laptopul de demo, cu serverul si un browser pornite. Warning-ul a venit abia la **+42 s de clip** (~66 s reale) dupa inceputul spike-ului, si doar din pragul absolut de 4,0/m². README promite 8-12 s. Dupa 10 s, `/ops` a coborat din warning in advisory, desi camera vedea in continuare 3,7-4,0/m², chiar sub pragul de 4. Cauza: la 3,2 s × viteza 60 = ~190 s simulate intre citiri, fereastra de 1800 s are sub 10 citiri (`MIN_SAMPLES`), deci z-score-ul si CUSUM nu pornesc deloc (`vision/tiers.py:28-30`, `:197-201`). Pe la ~97 s, bucla de demo a golit o data si motoarele serverului (bug-ul 1). Cu replay-ul inregistrat (2 s fix), warning-ul vine la ~14 s dupa spike si alerta apare pe `/ops` (`rule1_replay.log`: T=85,8 s). Pe un laptop nou clipul lipseste (nu e in repo). | Ritm garantat de 2 s: cadre mai mici sau sarite, model pe un fir separat, prag de timp pe citire. Baseline-ul si `MIN_SAMPLES` legate de numarul de citiri sau de timpul real, nu de 1800 s simulate. Un pas documentat pentru clip (URL Pexels si unde se pune). |
| 7. Secrete: nimic in repo sau in istoric | **PASS** | 41 de commit-uri, toate ref-urile (main, dev-c, dev-d, origin/*), 172 de cai care au existat vreodata (`all_paths.txt`): niciun `.env`, `.pem`, `.key`, credential sau token. In liniile adaugate din `git log -p --all` (`history.patch`), niciun format de cheie: `sk-`, `sk-ant-`, `AKIA`, `ghp_`, `github_pat_`, `xox*`, `AIza`, `PRIVATE KEY`, JWT, `hf_`, `glpat-`, URL cu user:parola. Nicio atribuire de tip key/secret/token/password. Obiectele unreachable (1 commit, 1 blob) sunt curate, iar `.gitignore` are `.env` si `.env.*`. In bundle apare doar numele `NEXT_PUBLIC_WS_URL`, fara valoare secreta. | Nimic. In istoric raman doar numele si emailurile autorilor, ca in orice repo. |
| 8. Demo de 4 min din butonul de scenariu, de 2 ori la rand, fara restart si fara erori | **FAIL** | **Butonul de scenariu nu exista.** `/ops` nu are niciun control, doar zonele si „Close” (`web/src/app/ops/page.tsx`). Reset-ul se face doar cu `Invoke-RestMethod ... /api/control` (server/README.md), iar prin tunel raspunde 403. Proxy: am apasat „butonul” prin POST reset, de 2 ori la rand, pe :8002 (`demo_twice.py`, `/ops` + 2 telefoane emulate, 4 min fiecare). **Ce a mers:**<br>- 0 erori in consolele browserelor si 0 erori in logul serverului;<br>- `/ops`: 964 de cadre in 481 s, deci 2,001 Hz, cu pauza maxima de 0,55 s;<br>- ambele rulari se termina in aceeasi stare (2,2504 / 2,7115, 15.765 de vizite, 78.825 lei).<br>**Ce nu a mers:** boost-ul declansat la 20 s (`b_test_03`, `b_test_04`) a raspuns `waiting_phones: 0` si **n-a ajuns pe niciun telefon in nicio rulare** (`demo_twice.stdout`). Separat, crearea unei promotii pe `/sponsor` produce o eroare de consola, `Failed to load resource: 404` pe `POST /api/boosts` (`sponsor_check.py`). | Un buton „Porneste scenariul” pe `/ops` (doar local, nu prin tunel) care face reset si urmeaza un scenariu fix de 4 minute, plus dovada a doua rulari curate, cu consola si logul serverului. |
| 9. Predare: README listeaza librarii, componente open-source, dataseturi, tool-uri AI si partile generate de AI | **FAIL** | README listeaza uneltele AI (Claude Code, Codex) si ce au scris. **Dar** librariile serverului si ale web-ului (FastAPI 0.167, uvicorn, pydantic, websockets, httpx2, Next.js 14.2.31, React 18.3.1, Tailwind 3.4.17, TypeScript) nu apar nicaieri cu versiune si licenta; singurul tabel e cel pentru `vision/` (`vision/README.md`). Au ramas texte necompletate: „Imaginea de test ... Sursa: *de completat*” si „Dev C. *De completat de Dev C: ce a scris, ce a decis...*” (`vision/README.md`). `AI_USAGE.md`, cerut la predare de `CLAUDE.md`, nu pomeneste deloc Claude Code (are doar Codex). Clipurile Pexels au doar ID-uri, fara URL si licenta. | Un tabel in README (sau `CREDITS.md`) cu toate dependintele Python si npm, versiunea si licenta lor. Placeholder-ele completate. Claude Code trecut in `AI_USAGE.md`. URL-urile si licenta clipurilor si a imaginii. |

## Cele 3 reparatii cu cel mai mare impact pe scor

1. **Regula 1 trebuie sa tina cap-coada.** E promisiunea centrala a proiectului, iar un jurat o poate rupe live pe `/ops`.
   - **Bucla de demo (`MP_LOOP`, implicit pornita, la ~97 s) sterge tier-urile camerei si alertele neconfirmate.**
     - In `rule1_replay.log`: warning la T=85,8 s; bucla la T=97,9 s readuce tier-ul la normal, apoi advisory; intre T=108,8 si 115,3 s, pe `/ops` apar 1 -> 9 boost-uri spre `stage_east`, desi camera vedea inca 3,5-3,9/m².
     - Warning-ul revine abia la 4,0/m², iar alerta „needs ack” a disparut fara ack.
     - Cauza e in `server/main.py:223-230` (`_restart_evening` goleste `engines`, `tiers` si `alerts`).
   - **Multimea simulata intra in continuare in zona in warning, iar vizitele si costul se numara.**
     - In `rule1_hold.log`, `stage_east` e tinut in warning de la 3,5 s, iar pe `/ops` sunt 0 boost-uri spre el.
     - Totusi, numarul de oameni sare de la 19.875 la 21.575 la t=660 si ajunge la 23.990 la t=4320.
     - `moved_total` creste de la 0 la 20.480, iar `reward_cost_lei` de la 0 la 102.400 (`server/sim_evening.py:154`; `sim/run.py:133` ia tier-urile doar din densitatea proprie).
   - **De facut:** tier-ul senzorilor sa treaca peste bucla si reset. Simularea sa primeasca tier-urile, sau metricile sa nu numere boost-urile spre zone blocate.
2. **Criteriile 4 si 8 printr-un singur flux de demo.**
   - Un buton de scenariu pe `/ops`, local.
   - Un boost declansat care ajunge garantat in <= 5 s. Acum, apasat intre ~11 s si ~41 s dupa reset, nu ajunge in 5 s sau nu ajunge deloc. Apasat la 20 s, a ajuns la 0 telefoane in ambele rulari (`demo_twice.stdout`).
   - Doua rulari curate inregistrate.
   - Proba pe un iPhone si un Android reale, prin tunel.
3. **Harta colorata dupa incarcare si documentatia de predare.**
   - Harta e un fix de minute pentru criteriul 2.
   - Documentatia acopera criteriul 9: lista completa de librarii si licente, placeholder-ele completate, Claude Code in `AI_USAGE.md`.
   - Fara ele pica doua criterii care nu au nimic de-a face cu calitatea tehnica.

## 3 intrebari pe care le-ar pune juriul

1. **„In seara voastra «fara sistem» varful e 2,71/m², sub propriul vostru prag advisory de 3/m². In ambele rulari, toate cele 19.446 de stari de zona sunt «normal». Ce problema de siguranta rezolva balancer-ul aici, si ce se intampla intr-un scenariu care chiar trece de 4/m²?”**
   - Legat de asta, -17% vine din doua presupuneri: 45% dintre oameni accepta, iar cei care accepta ajung instant.
   - `stage_east` creste cu +1.780 de oameni intr-un singur pas de 10 s, desi drumul pe jos e de 240 s. Formula de mers `v = 1,34(1-ρ/5,4)` din plan nu e implementata.
   - Juriul va intreba cat de sensibil e rezultatul la cele doua presupuneri.
2. **„Sponsorul plateste pe vizita verificata. Cum e verificata?”**
   - Un telefon intrat din QR-ul de pe proiector (fara zona, exact cazul juratilor) poate face accept si claim in aceeasi secunda, fara cod, si primeste `{"ok": true, "flags": []}`. Acelasi lucru cu zona `stage_main` da `too_fast` (`fraud_probe.log`).
   - „Codul rotit la 30 s” e generat in browser cu `Math.random()` (`web/src/app/p/page.tsx:35`). Serverul verifica doar sa nu fie refolosit si accepta claim-uri si fara cod.
   - Isolation Forest da ritmul maxim (`PACE_CAP`) cand nu exista drum, deci claim-ul fara zona arata „cinstit” (`vision/fraud.py:238-240`, `:268-269`).
3. **„Prognoza la 15 minute e mai buna decat «ramane cum e acum»?”**
   - Nu: pe partea din seara care se misca (t <= 4340), eroarea medie absoluta e mai mare decat la prognoza naiva:
     - `stage_main`: 0,140 fata de 0,113;
     - `stage_east`: 0,049 fata de 0,027;
     - `food_court_a`: 0,059 fata de 0,033.
   - Cea mai mare eroare e la t=1800: prognozeaza 151%, iar dupa 15 minute sunt 103%.
   - Cu prognoza, varful cu balancer e chiar putin mai mare: 2,2504 fata de 2,2437. Pe `/ops` apare „in 15 min: 128%”.

## Alte bug-uri si riscuri (dev paranoic)

1. **Bucla de demo sterge warning-ul si alertele nevalidate.** Detalii si dovezi la reparatia 1 (`rule1_replay.log`, `server/main.py:223-230`). Acelasi efect il are si reset-ul manual.
2. **Multimea simulata si metricile ignora tier-ul camerei.** Vezi reparatia 1 (`rule1_hold.log`). Pe `/ops`, „Vizite (simulate)” si „Reward spend” cresc cu oameni trimisi intr-o zona inchisa.
3. **Stratul statistic al tier-urilor se opreste singur cand camera e lenta.** Peste ~3 s pe citire, la viteza 60, z-score-ul si CUSUM nu mai pornesc. Raman doar pragurile absolute, iar warning-ul palpaie: warning -> advisory dupa 10 s la 3,7-4,0/m², chiar sub pragul de 4 (`cv_check.log`; `vision/tiers.py` `BASELINE_S=1800`, `MIN_SAMPLES=10`, `HOLD_REAL_S=10`).
4. **Regula 2, „split across several cold zones”, e incalcata in practica.**
   - 175 din 191 de valuri ale balancer-ului au o singura destinatie (`sim_probe.py`).
   - Cauza: dupa primul boost, ceilalti agenti eligibili sunt deja notificati, iar boost-urile cu 0 tinte sunt aruncate (`sim/run.py:149-168`).
   - Boost-urile active in acelasi timp ating pana la **47,2%** din `stage_main` (18.245 din 38.620 la t=940). Fiecare val ramane sub 20% (maxim 19,0%).
   - Testul (`tests/test_hard_rules.py:35-46`) verifica doar `plan_boosts`.
5. **Regula 4 e citita diferit in sim si pe server.**
   - Simularea trimite oferte tintite si celor sub 16 ani: 676 de agenti (3.380 de oameni), plus 1.059 de agenti de 16-17 ani. Apelul e `select_targets(..., personalized=False)` (`sim/run.py:153-154`).
   - Serverul considera orice oferta tintita la <16 personalizare si o interzice (`server/phones.py:276`).
   - Ramurile `personalized=True` si `alcohol_reward=True` sunt testate, dar nu sunt folosite nicaieri in cod.
6. **Anti-frauda e goala pentru telefoanele fara zona,** adica fluxul de demo. Codul rotit e cosmetic (vezi intrebarea 2, `fraud_probe.log`).
7. **Expunere publica prin tunel.**
   - README publica URL-ul lui `/ops`. Prin tunel raspund si `/docs` (Swagger) si `/api/state`. Alertele, cu actiunile sugerate (de exemplu „pregateste echipele medicale”), ajung la oricine are linkul, in tensiune cu regula 5.
   - `POST /api/join` nu are autentificare si nici limita de rata. Dupa `MAX_ATTENDEES=5000` de id-uri false, un telefon real primeste 503 (`server/main.py:39`, `:393-394`). Masurat pe un server mock al meu (:8003), cu antetul `cf-ray` ca prin tunel: 5000 de join-uri false au mers in **6,2 s**, iar join-ul unui jurat a primit apoi **503** (`join_flood.log`). Oricine are linkul din README poate opri demo-ul in cateva secunde.
   - `POST /api/event` cere doar `attendee_id`, deci oricine stie un id poate face accept, decline sau claim in numele lui (`fraud_probe.log`: un decline facut pentru alt id a primit `ok: true`).
8. **`/sponsor` e doar local** (`sponsor_check.py`, `sponsor_after.png`, `p_with_local_promotion.png`).
   - Promotiile stau in `localStorage`, iar `POST /api/boosts` nu exista pe server: 404 si eroare in consola (`web/src/lib/promotions.ts:59`).
   - Pe `/p` din acelasi browser, un participant de **16-17 ani care a ales „No thanks”** vede totusi „ACTIVE PROMOTIONS · Free lemonade · VIEW” (regula 3: doar cu opt-in). Filtrul nu verifica `opt_in` (`web/src/app/p/page.tsx:62-63`). Promotia nu mai e verificata nici la regula 1 dupa creare, iar claim-ul creste local „verified visits” (`promotions.ts:49-55`, `p/page.tsx:161-163`).
   - `/sponsor` afiseaza „VERIFIED VISITS · ENGINE 20,485”. Sunt mutari simulate, instantanee, nu vizite verificate; `/ops` le spune corect „Vizite (simulate)”.
   - Moneda e € pe `/sponsor` si lei pe `/ops`.
   - „Until” la promotiile locale e calculat din ora epocii (`Date.now()` amestecat cu ora simulata).
9. **Metrici false in `State`:**
   - `wait_s` e 0 peste tot, deci `/ops` arata „wait 0m” si „Queue wait”, desi `CLAUDE.md` promite cozi;
   - `pressure` e 0,0, iar `minutes_over_4`, `avg_wait_bar_s` si `exit_rate_ppm` sunt 0;
   - `accept_rate` e fixat la 0,12, desi simularea foloseste 0,45 (`sim/run.py:159`, `:171-172`, `:177-179`).
10. **Seara e statica dupa t=4340 din 32.400 (13%),** de aici bucla la ~97 s. Un demo de 4 minute inseamna ~2,5 bucle, iar cifrele de pe `/ops` (varf, vizite, lei) o iau de la zero de fiecare data.
11. **`/ops` arata intai cifre mock.** HTML-ul static e pre-randat cu mock-ul: `WITH BALANCER 3.10`, ora 20:21, `Moved 5,200`, „Mock state · awaiting WebSocket” (`web/out/ops/index.html`). Pe un tunel lent, juriul vede intai cifre false.
12. **`/ops` e confuz la warning.**
    - „Warning · Closed to offers” apare pe East stage la 0,92/m² si 46% (`ops_cv_warning.png`): densitatea camerei nu se vede pe zona, doar in textul alertei.
    - Nu exista lista de alerte si nici buton de ack: alertele apar doar dupa click pe zona, iar ack-ul se face doar prin API.
13. **Zonele hartii sunt scrise de mana in `web/src/lib/mock.ts`** (`zoneMeta`), cu alte nume decat scenariul: „Partner lounge” in loc de „Sponsor Lounge”, „Food court” in loc de „Food Court A”. O zona noua in `saturday.json` nu ar aparea pe harta.
14. **Regula 3 e in timp simulat.** Pe un telefon real, trei notificari pot veni la ~30 s distanta, iar fiecare reset sterge istoricul. In cele doua demo-uri de 4 minute, iPhone-ul emulat a primit 5 oferte in ~8 minute reale (`b_245_2_r11`, `b_65_1_r12`, `b_auto_001`, `b_65_1_r15`, `b_auto_003`; `demo_twice.stdout`). Pentru un om real asta inseamna 5 notificari in 8 minute.
15. **Afirmatii din README care nu se confirma:**
    - „warning in 8-12 s” (masurat live: 42 s);
    - „~1,1 s pe citire” (masurat: 3,2 s);
    - „/p pe un telefon” (e emulator).
    - `CLAUDE.md` (sectiunea Tech) spune inca ca `/ops` ruleaza pe :3000.
16. **Mici:**
    - `/p` amesteca romana (recompensa, „Oferta s-a incheiat.”) cu engleza (restul interfetei).
    - Pe `/ops` lipseste butonul de comparatie cu sau fara sistem; seara „fara” e doar o cifra precalculata.
    - Playbook-ul cere `/api/control` cu play, pauza, viteza, scenariu si balancer (`docs/playbook.md:355`), dar serverul are doar `reset` si `test_boost`.
