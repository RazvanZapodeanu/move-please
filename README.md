# MOVE, PLEASE!

Load balancer de multime, in timp real, pentru festivaluri (Hackstage 2026). Cand o zona se umple, sistemul trimite oferte optionale (o recompensa intr-o zona mai libera) unei parti mici din public, direct pe telefon, dintr-un QR, fara aplicatie. Siguranta are prioritate: o camera masoara densitatea, iar nicio oferta nu trimite oameni spre o zona aglomerata.

<p>
  <img src="docs/img/ops.png" alt="/ops: zonele colorate dupa cat de pline sunt (Main Stage portocaliu, peste capacitatea planificata), nivelul de risc ca eticheta separata (East Stage in warning de la camera), prognoza la 15 minute, detaliile Main Stage si varful de densitate fara si cu balancer" width="620">
  <img src="docs/img/phone.png" alt="/p pe telefon: o oferta optionala" width="200">
</p>

*Stanga: `/ops`, ecranul de operatiuni, cu detaliile Main Stage deschise (click pe zona). Dreapta: `/p` pe un telefon, cu o oferta primita singura. Ambele sunt capturi din serverul care ruleaza demo-ul.*

**Problema.** La Beach, Please! 2026, in ziua a treia, au fost 155.000 de participanti intr-o singura zi ([Zile si Nopti, 12 iulie 2026](https://zilesinopti.ro/?p=867524)). La o asemenea multime, o zona care se umple peste limita devine un risc de siguranta, iar zonele libere din jur raman nefolosite. Seara noastra simulata are aceeasi marime: 155.000 de oameni.

**Demo live:** https://laugh-derek-marks-sandwich.trycloudflare.com/ops/ (telefoanele: https://laugh-derek-marks-sandwich.trycloudflare.com/p/). Linkul e temporar si merge doar cat ruleaza laptopul cu serverul.

## Ce merge acum

- **Simularea, fara si cu balancer.** O seara de festival fictiva (6 zone, 155.000 de oameni, seed 42) ruleaza de doua ori. Seara are 15 valuri de oameni, de la 18:10 la 03:00: concerte pe cele doua scene, cina, bar, chill garden, lounge-ul sponsorului. Pe langa ele, oamenii se plimba intre zone, deci harta se misca toata seara. Pe `/ops`, varful de densitate e **3,46 oameni/m² fara balancer** si **2,88 cu balancer (−17%)**, exact cifrele pe care le da `python -m sim.run`. Metrica e cea mai mare densitate medie de zona (oameni / suprafata zonei) atinsa pana in acel moment. Fara balancer, o zona sta la 3/m² sau peste (pragul de advisory) **~64 de minute**; cu balancer, **0 minute**. Tot acolo, la finalul serii (03:00): **75.940 de vizite (simulate)** si **379.700 lei** cost al recompenselor (5 lei pe vizita). Harta se actualizeaza de 2 ori pe secunda. Culoarea zonei arata cat de plina e, fata de capacitatea planificata: verde sub 70%, galben 70–100%, portocaliu 100–150%, rosu de la 150%. Toate zonele sunt planificate la 2 oameni/m², deci 150% inseamna 3 oameni/m², pragul de la care incepe riscul (tier-ul advisory). Nivelul de risc (tier-ul, din densitate, z-score si camera) e o eticheta separata pe zona: o zona poate fi la 106% si inca „Normal”, sau la 45% si in „Warning” de la camera. Fiecare zona arata si prognoza („in 15 min: X%”). Un click pe zona (pe harta sau in lista) deschide detaliile ei: oameni, densitate, incarcarea acum si peste 15 minute, tendinta, rolul pentru balancer, boost-urile care pleaca si care vin, alertele.
- **Oferte pe telefon, din QR.** Pagina `/p` cere grupa de varsta si un „Da” explicit, apoi primeste ofertele pe WebSocket (sunet, flash, ecran aprins). Acceptul si confirmarea vizitei trec prin anti-frauda: drumul pe jos (pentru `too_fast` si `impossible_travel`), duplicate, rafale si intrari-iesiri repetate (farming). Peste reguli, un Isolation Forest marcheaza vizitele care nu seamana cu cele cinstite (vezi „AI/ML in produs”). Codul de confirmare se roteste la 30 s.
- **Reguli de siguranta, verificate de server la fiecare oferta:**
  - nimeni nu e trimis spre sau printr-o zona in warning (circuit breaker), verificat de trei ori: de balancer, care vede tier-ul camerei; cand porneste boost-ul; cand pleaca oferta spre telefon;
  - un boost atinge cel mult 20% din oamenii unei zone;
  - maxim 3 oferte pe seara, la cel putin 30 de minute simulate distanta (30 s reale in demo, la viteza 60x), doar cu opt-in;
  - nimic cu alcool sub 18 ani si nicio oferta tintita sub 16 ani;
  - texte publice neutre.

  Tier-urile (normal, advisory, warning, critical) vin din pragurile 3 / 4 / 5 pers/m², plus abatere robusta (mediana/MAD), CUSUM, presiune si histerezis. Prin tunel, comenzile de operator (reset, senzori, confirmarea alertelor) sunt blocate (403).
- **Camera calibrata pe o numaratoare manuala.** Densitatea vine din video, cu DM-Count pre-antrenat: suma hartii de densitate pe zona, impartita la aria reala (omografie). Pe clipul de test, modelul numara cu ~25% sub o numaratoare de mana (124 de capete), asa ca am pus un factor de 1,34. Un val de densitate injectat da warning in 8-12 s (8 s cu modelul pe video, ~12 s pe server, din replay), apare ca alerta pe `/ops` si opreste ofertele spre zona camerei. Detalii in [vision/README.md](vision/README.md#cv-pe-video).

## Cine plateste

- **Sponsorii** platesc pentru fiecare vizita confirmata la zona sau la standul lor (in simulare, 5 lei pe vizita). Pe `/ops` se vad numarul de vizite si costul total al recompenselor.
- **Festivalul** castiga zone mai putin aglomerate (mai putin risc, cozi mai scurte) si vanzari mai mari la barurile si standurile din zonele libere, unde oamenii ajung datorita ofertelor.

## AI/ML in produs

AI-ul ruleaza in produs, nu a fost folosit doar la scrierea codului. Mai jos e doar ce exista in cod si unde ruleaza.

- **Numararea multimii din video (deep learning).** Modelul DM-Count (retea convolutionala, pre-antrenata pe ShanghaiTech Part A, prin lwcc) transforma un cadru la fiecare 2 s intr-o harta de densitate, pe CPU (~1,1 s pe citire). Suma pe zona da numarul de oameni, corectat cu factorul 1,34 din numaratoarea manuala; impartit la aria reala, da pers/m². Ruleaza in `vision/cv/counter.py`, prin `python -m vision.run --camera cam_square`. In demo se pot reda si citirile inregistrate cu acelasi model (`--replay`), fara sa mai ruleze modelul. Rezerva: CSRNet. N-am antrenat si n-am ajustat niciun model.
- **Detectia de anomalii pe densitate (statistica, nu ML antrenat).** `vision/tiers.py` calculeaza un z-score robust (mediana/MAD pe ultimele 30 min), CUSUM pentru cresteri care se aduna si presiunea Helbing (densitate × varianta vitezelor din fluxul optic). Din ele ies tier-urile care blocheaza ofertele (regula 1). Ruleaza pe server, la fiecare citire.
- **Isolation Forest (ML nesupervizat) in anti-frauda, activ pe server.** Fiecare seara porneste cu modelul antrenat pe 2000 de vizite cinstite sintetice (presupuneri scrise in `vision/fraud.py`, `honest_claim_rows`), ca sa mearga de la prima vizita. La fiecare 10 vizite reale, serverul il reantreneaza pe ele plus cele sintetice, intr-un fir separat, fara sa opreasca actualizarile de 2 ori pe secunda. Se uita la vizitele din ultima ora si la ritm (timpul de la accept / timpul de mers). Marcheaza (`unusual_pattern`, in logul serverului) vizitele facute in 0,5-0,65 × timpul de mers: regula `too_fast` refuza abia sub 0,5 ×. Nu marcheaza nimic intre 0,7 × si 3 ×, nici telefoanele fara zona. Doar marcheaza, nu refuza: recompensa se plateste. Pe datele de test din `vision/` prinde un trisor cu 4 vizite pe ora la 0,6 × pe 30 din 30 de seed-uri, cu 1,3% alarme false.
- **Prognoza pe 15 minute (statistica, nu ML antrenat).** `sim/forecast.py` netezeste incarcarea fiecarei zone cu EWMA (alpha 0,3 la fiecare pas de 10 s) si ii adauga tendinta (metoda Holt), apoi o prelungeste 15 minute. `/ops` o arata la fiecare zona („in 15 min: X%”), doar pentru echipa: balancer-ul porneste pe incarcarea de acum.
- **Balancer-ul (`sim/balancer.py`) e pe reguli, nu ML.**
  - zona fierbinte: incarcarea de acum peste 85% (se opreste sub 75%); zone reci: sub 50%;
  - doar trasee fara zone in warning;
  - cel mult 20% din zona, impartit pe cel putin doua zone reci, dupa locul liber din fiecare.

  In simulare, 45% dintre cei care primesc o oferta o accepta (aleator, cu seed). Balancer-ul porneste la 18:14 (`t` = 860). Am incercat si sa porneasca pe prognoza: pornea la 18:10 si muta mai multi oameni (82.965 fata de 75.940), dar varful serii iesea mai mare (2,97 fata de 2,88). Motivul e masurat: pornind mai devreme, consuma mai repede cele 3 oferte pe seara ale fiecarui om (regula 3). La 23:00, cand vine valul de pe Main Stage care da varful, 77% dintre cei cu opt-in isi folosisera deja ofertele, fata de 62% pe incarcarea de acum. De aceea prognoza ramane doar afisata (`sim/run.py`, `forecast=True` o reactiveaza pentru comparatie).
- **Fara LLM la rulare.** Textele catre public si alertele sunt template-uri fixe.

## Ce e simulat si ce e real

| Simulat | Real |
|---|---|
| multimea: 31.000 de agenti × 5 oameni, scenariul fictiv `shared/scenarios/saturday.json`, viteza 60× (un minut simulat pe secunda) | telefoanele: browser real, din QR, prin tunel; ofertele, acceptul si confirmarea trec prin server si anti-frauda |
| cine accepta ofertele in simulare (45%, cu seed), vizitele si costul de pe `/ops` | regulile de siguranta, aplicate pe server pentru fiecare oferta |
| sponsorii, festivalul si recompensele (toate fictive) | numaratoarea din video pe un clip real (Pexels); in demo, citirile inregistrate din el sunt redate catre server si schimba tier-ul zonei East Stage |

**Limite cunoscute:**
- **Camera schimba doar tier-ul zonei.** Balancer-ul ocoleste zona, dar densitatea afisata ramane cea simulata.
- **Bucla de demo:** la 03:00, dupa ~9 minute reale, seara reia singura de la 18:00. Tier-urile camerei si alertele raman.
- **Butoane de scenariu pe `/ops`** (Reset, Trimite oferta de test): apar doar pe laptopul cu serverul. Prin tunel nu apar, iar serverul refuza actiunile cu 403.
- **Mod demo** (implicit): fiecare telefon primeste oferte de test automate (prima la ~15 s, apoi la ~60 s), cu aceleasi reguli. Ofertele demo si boost-ul de test au prioritate fata de ofertele balancer-ului, ca telefoanele juratilor sa primeasca sigur prima oferta. Balancer-ul muta in continuare multimea simulata, iar pe telefoane ajunge abia cand telefonul e deja la Food Court.

## Cum il pornesti

Windows, Python 3.12, din radacina repo-ului. Exportul web (`web/out`) e in repo, deci nu e nevoie de Node pentru demo.

```
py -3.12 -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install -r server\requirements.txt numpy==2.5.4 scikit-learn==1.10.0
..\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Deschide http://127.0.0.1:8000/ops/ si http://127.0.0.1:8000/p/. Prima pornire calculeaza seara in ~20 s, iar urmatoarele pornesc sub o secunda, din cache.

- **Prin tunel**, pentru telefoane si alt laptop: `cloudflared tunnel --url http://127.0.0.1:8000`.
- **Camera** pe video cere `vision\requirements.txt` (PyTorch, OpenCV, lwcc).
- **Teste:** `..\.venv\Scripts\python.exe -m pytest -q tests server vision`.
- **Detalii** (comutatoare `MP_*`, protocolul telefonului, reset, boost de test): [server/README.md](server/README.md).

## Structura

```
sim/      simularea si balancer-ul (NumPy)
vision/   densitate din video, tier-uri, anti-frauda
server/   FastAPI: REST + WebSocket; serveste /ops, /sponsor si /p
web/      Next.js + Tailwind (sursa in web/src; web/out = exportul static)
shared/   contractele de date (contracts.md) si scenariul saturday.json
tests/    testele regulilor dure pentru sim/
docs/     jurnalul proiectului (LOG.md), criterii, playbook
```

## Echipa

- **Dev A:** simularea si balancer-ul (`sim/`, `tests/`, scenariul).
- **Dev B:** interfata web: `/ops`, `/sponsor`, `/p` (`web/`).
- **Dev C:** senzori si siguranta: CV, tier-uri, anti-frauda (`vision/`).
- **Dev D:** serverul si integrarea (`server/`), preluate in timpul hackathonului de Dev C.

## Librarii, licente, modele si date

Versiunile sunt cele fixate in `server/requirements.txt`, `vision/requirements.txt` si `web/package.json` (cu `web/package-lock.json` pentru dependentele lor). Licentele sunt luate din metadatele pachetelor instalate: `importlib.metadata` pentru Python, `package.json` din `node_modules` pentru web.

**Server (`server/`, Python 3.12).** Serverul importa si `vision.tiers`, `vision.fraud` si `sim/`, deci foloseste si NumPy si scikit-learn.

| Librarie | Versiune | Licenta | La ce o folosim |
|---|---|---|---|
| FastAPI | 0.167.0 | MIT | REST si WebSocket; serveste exportul static (`/ops`, `/sponsor`, `/p`) |
| Starlette (vine cu FastAPI) | 1.10.0 | BSD-3-Clause | rutare, WebSocket, fisiere statice, `TestClient` |
| uvicorn | 0.56.0 | BSD-3-Clause | serverul ASGI |
| websockets | 17.4 | BSD-3-Clause | WebSocket-ul din uvicorn |
| Pydantic (+ pydantic-core 2.50.5) | 2.14.4 | MIT | validarea contractelor: `SensorReading`, join, event, control |
| NumPy | 2.5.4 | BSD-3-Clause (plus 0BSD, MIT, Zlib, CC0-1.0 pentru parti incluse) | simularea (`sim/`), prognoza, tier-urile, anti-frauda |
| scikit-learn (cu SciPy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0) | 1.10.0 | BSD-3-Clause | Isolation Forest in anti-frauda |
| pytest | 9.2.0 | MIT | teste |
| httpx2 | 2.18.1 | BSD-3-Clause | clientul HTTP al `TestClient` in teste |

**Web (`web/`).** Fara SDK de harti si fara fonturi sau scripturi de pe CDN: harta e SVG.

| Librarie | Versiune | Licenta | La ce o folosim |
|---|---|---|---|
| Next.js | 14.2.31 | MIT | `/ops`, `/sponsor`, `/p`, exportate static |
| React, React DOM | 18.3.1 | MIT | interfata |
| Tailwind CSS | 3.4.17 | MIT | stiluri |
| PostCSS, Autoprefixer | 8.5.6, 10.4.21 | MIT | build-ul CSS |
| TypeScript | 5.8.3 | Apache-2.0 | tipuri, verificate la build |
| @types/node, @types/react, @types/react-dom | 22.15.30, 18.3.23, 18.3.7 | MIT | tipuri |

**Vision (`vision/`).** NumPy, scikit-learn, requests (Apache-2.0), OpenCV (Apache-2.0), PyTorch si torchvision (CPU), lwcc (MIT) si pytest. Tabelul complet, cu versiuni si licente, e in [vision/README.md](vision/README.md#pentru-predare-criteriul-9-ce-foloseste-vision).

**Modele si date.**
- **Modele pre-antrenate:** DM-Count (model principal) si CSRNet (rezerva), luate prin lwcc. Sunt antrenate pe ShanghaiTech Part A si B; noi nu am antrenat si nu am ajustat niciun model.
- **Clipuri video:** Pexels, ID-urile 12310138, 14968258 si 15544657 (`cam_square`). Nu sunt in git.
- **Date sintetice:** generate cu seed 42: multimea din `sim/` si `shared/scenarios/saturday.json`, citirile din `vision/synthetic.py`, cele 2000 de vizite cinstite pe care porneste Isolation Forest.
- **Date personale reale:** niciuna. Festivalul, sponsorii si artistii sunt fictivi.

**Unelte folosite in afara repo-ului.**

| Unealta | Versiune | Licenta | La ce o folosim |
|---|---|---|---|
| cloudflared | 2026.12.0 | Apache-2.0 | quick tunnel spre `:8000`, pentru telefoane si `/ops` |
| Playwright pentru Python, cu Microsoft Edge | 1.66.0 | Apache-2.0 | testele din browser, rulate local (scripturile nu sunt in repo) |

## Unelte AI

- **Claude Code (Claude Opus 5.5).** A scris codul si testele din `vision/` si `server/` si integrarea. La cererea lui Dev C, a lucrat si in `web/` (partile care vorbesc cu serverul, harta si detaliile din `/ops`, butoanele de scenariu) si in `sim/` (seara pas cu pas, prognoza, scenariul pentru toata seara). Detaliile sunt in [AI_USAGE.md](AI_USAGE.md).
- **OpenAI Codex.** A asistat la `sim/`, `tests/` si `web/`; detaliile sunt in [AI_USAGE.md](AI_USAGE.md).
- **Ce s-a decis si de ce:** in `docs/LOG.md`.
- **Librariile, licentele, modelele pre-antrenate, datele si uneltele AI pentru `vision/`:** sectiunea [Pentru predare (criteriul 9)](vision/README.md#pentru-predare-criteriul-9-ce-foloseste-vision) din `vision/README.md`.
