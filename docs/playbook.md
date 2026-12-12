# Hackstage 2026 - playbook MOVE, PLEASE!

Dec 10, 2026

## TL;DR si decizii

Construim **MOVE, PLEASE!**: un load balancer pentru oameni la festival, pe provocarea Live & Festivals, gandit pentru Beach, Please! si NIBIRU.

Pitch intr-o fraza: vede unde se aglomereaza festivalul, prezice unde se aglomereaza in 15 minute si muta 5-10% din oameni cu recompense platite de sponsori, fara sa trimita pe nimeni intr-o zona periculoasa.

**Ce aratam in demo**

- simularea unei seri reale de festival, fara balancer vs cu balancer: varf de densitate, cozi, val de iesire, vizite la sponsori
- boost-uri live pe telefoanele juratilor, intrati din QR, fara instalare
- safety: alerte pe niveluri si circuit breaker
- sponsori: vizite verificate si cost per vizita
- experiment real in sala: doar bonus, daca ramane timp

**Decizii luate**

| Decizie | Ce am ales | De ce |
| --- | --- | --- |
| Idee | crowd load balancer, ideea cu care ne-am inscris | Selly (CEO Beach, Please! si NIBIRU) e jurat |
| Echipa | 4 oameni: Dev A, Dev B, Dev C, Dev D | fiecare are un modul separat si lucreaza in paralel |
| Modulul de safety (Dev C) | senzori + safety: CV, anomaly detection, anti-frauda | ML aplicat + computer vision; e separat de rest, deci se poate taia primul daca ramanem in urma |
| Notificari | actualizari live in pagina (WebSocket), nu push | push-ul web pe iPhone cere instalare pe ecranul principal |
| Rulare | local pe un laptop + Cloudflare Tunnel + hotspot propriu | Wi-Fi-ul cu 1.100 de oameni nu e de incredere |
| Cost | sub 30 $, doar API de LLM | restul e open-source |

**Status:** research si design gata. Codul se scrie de sambata, 12 decembrie, ora 10:00. Regulamentul interzice cod scris inainte.

## Hackstage: reguli, punctaj, juriu

Sunt 350 de echipe si maxim 11 finalisti, alesi de jurati cand trec pe la mese in timpul build-ului. Avem nevoie de ceva vizual care merge devreme. Surse: [site](https://hackstage.ai/), [regulament](https://hackstage.ai/rules).

**Program (ora Bucurestiului)**

| Cand | Ce |
| --- | --- |
| Sam 12 dec, 08:00-09:30 | check-in |
| Sam 09:30-10:00 | deschidere |
| Sam 10:00 - Dum 10:00 | build non-stop |
| Dum 13 dec, 10:00-11:00 | predare proiect + selectie |
| Dum 11:00-13:00 | demo live + jurizare |
| Dum, pe loc | anuntarea castigatorilor |

Loc: HALO Events, Bucuresti. 1.100 de participanti in 350 de echipe, din peste 2.000 de inscrieri.

**Punctaj** (fiecare jurat da 1-4 pe fiecare criteriu)

| Criteriu | Pondere | Ce inseamna pentru noi |
| --- | --- | --- |
| Impact | 30% | cifre din simulare: cozi, densitate, vizite la sponsori |
| Functionalitate | 25% | urmarita si in timpul build-ului: merge cap-coada, live |
| Originalitate | 20% | bucla inchisa: recompense + safety + invatare |
| Aplicabilitate | 15% | modul in app-ul Beach, Please!, bratari, NIBIRU toata vara |
| Prezentare | 10% | pitch clar de 4 minute |

Sub media ponderata 2,5 premiul nu se acorda. La egalitate decide media la Impact, apoi la Functionalitate. Demo: maxim 4 minute + maxim 3 minute de intrebari.

**Reguli care ne afecteaza**

- codul se scrie doar in timpul evenimentului; idee, schite si research se pot aduce
- librarii si framework-uri open-source permise, cu respectarea licentelor
- AI obligatoriu, orice tool, prin conturile noastre
- voce sau chip generat cu AI doar pentru artisti din roster-ul Global Records; orice alt deepfake e interzis
- continutul generat cu AI se eticheteaza
- date personale reale nu intra in tool-uri AI fara baza legala; la teste folosim date fictive
- materialele de la organizator sunt confidentiale, doar pentru eveniment, si se sterg dupa
- la predare: link (prototip, repo, prezentare sau video) + descriere cu librarii, componente open-source, dataseturi, tool-uri AI si partile facute de AI
- repo privat: acces de citire pentru juriu si organizator
- prezenta fizica in Bucuresti pe toata durata

**Juriul (14)**

| Jurat | Rol |
| --- | --- |
| Andrei Selaru (Selly) | CEO Beach, Please!, fondator NIBIRU |
| Mihai Ionica | web developer, Nibiru / Beach, Please! |
| Stefan Lucian | CEO Global Records, fondator Global Records Group |
| Alex Cotofana | Head of Marketing, Global Records |
| Alexandra Craciunescu | Music Distribution & Web Developer, Global Records |
| Laurentiu Balasa | CEO si cofondator, Bible Chat |
| Marius Iordache | CTO si cofondator, Bible Chat |
| Marius Stancu | Chief Creative Officer, Bible Chat |
| Dan Oros | Google, antreprenor si AI advisor |
| Andrei Pitis | CEO si cofondator, Genezio (monitorizare si control pentru sisteme AI) |
| Alexandra Hash | CEO & Head of Film, Vidra Productions |
| Claudiu Ilioiu | General Manager, WBT |
| The Motans | artist si investitor |
| Alex Cotoi | producator muzical |

Cei mai relevanti pentru noi: Selly si Mihai Ionica (clientul si integrarea), Bible Chat (produs + executie), Pitis (AI de incredere).

**Premii si dupa:** 10.000 / 3.000 / 2.000 EUR brut, impartite egal intre membri. Organizatorul poate cumpara in 12 luni o licenta neexclusiva de uz intern, 1.000 EUR per proiect. Oferte de colaborare sunt posibile pentru oricine, dar nu garantate. Organizatorul legal e Selly Media Network SRL, cu scop declarat de recrutare.

**Intrebari deschise pentru organizatori**

- [ ] Ne pot da harta NIBIRU, capacitatile pe zone si programul pe ore?
- [ ] Avem voie cu QR-uri in sala si un mini-experiment opt-in cu participantii?
- [ ] Cand trec juratii pe la mese?

## Ideea: MOVE, PLEASE!

MOVE, PLEASE! muta o parte din public din zonele care se umplu spre zonele libere, cu informatie si recompense platite de sponsori. Blocheaza orice actiune care ar crea pericol.

### Problema, in cifre

- Beach, Please! 2026: peste 600.000 de participari in 5 zile, aproape 30.000 de turisti straini, 22 de hectare de festival ([Zile si Nopti](https://zilesinopti.ro/?p=867737)).
- Record: 155.000 de oameni intr-o singura zi, sambata 11 iulie, la NIBIRU ([Zile si Nopti](https://zilesinopti.ro/?p=867524)).
- 3 scene (Beach, Please! principala, The Essence, NIBIRU Arena), \~1.000 de agenti de paza, peste 150 de camere de supraveghere ([Revista Biz](https://www.revistabiz.ro/se-deschide-beach-please-iar-apoi-se-deschide-si-nibiru-cea-mai-noua-statiune-de-pe-litoral/)).
- Cozile la intrare sunt o problema cunoscuta: bratarile se ridica din timp tocmai ca sa le evite ([Gandul](https://www.gandul.ro/actualitate/ce-este-strict-interzis-sa-aduci-in-incinta-festivalului-beach-please-regulamentul-oficial-de-acces-20942298)).
- Sponsorii platesc deja pentru flux: eMAG a dat abonatilor Genius poarta separata la festival si acces gratuit pe promenada NIBIRU pana la 19:00 ([StartupCafe](https://startupcafe.ro/selly-emag-proiecte-nibiru-beach-please-beneficii-abonati-genius-99563)).
- NIBIRU a trecut de 1.000.000 de vizite dupa 24 de zile; cifra e confirmata de Festipay, care face platile cashless ([Zile si Nopti](https://zilesinopti.ro/2026/08/10/nibiru-depaseste-pragul-1000000-vizite/)).
- Transport: 100 de autobuze si microbuze; la intoarcere pleaca din ora in ora intre 00:00 si 03:00, apoi cand se umplu, pana la 06:00 ([Revista Biz](https://www.revistabiz.ro/se-deschide-beach-please-iar-apoi-se-deschide-si-nibiru-cea-mai-noua-statiune-de-pe-litoral/)).
- Varsta: peste 14 ani; 14-15 doar cu parinte care are bilet, 15-18 cu acord semnat de parinti ([Gandul](https://www.gandul.ro/actualitate/ce-este-strict-interzis-sa-aduci-in-incinta-festivalului-beach-please-regulamentul-oficial-de-acces-20942298)).

Datele exista deja: bratari, plati Festipay, 150+ camere, app cu program si favorite ([App Store](https://apps.apple.com/mx/app/beach-please/id6517347898)). Lipseste creierul care le transforma in actiuni.

### Pragul de siguranta

- Peste 4 persoane/m² multimea e instabila; in aer liber se planifica la 2 persoane/m² ([Stockton Council](https://stockton.gov.uk/2i-crowd-dynamics)).
- O iesire duce \~82 persoane pe minut pe metru de latime (75 pentru public mai in varsta); evacuarea tinta e sub 10 minute (aceeasi sursa).
- Densitatea singura nu ajunge. Helbing defineste "crowd pressure" = densitate × varianta vitezelor; la Hajj 2006 turbulenta a pornit peste \~0,02/s², iar accidentul a urmat la \~10 minute ([Helbing et al.](https://arxiv.org/pdf/1309.1609)).
- Semnalul timpuriu: undele stop-and-go au aparut cu peste 30 de minute inainte (aceeasi sursa).

### Cum functioneaza

1. **Vede**: densitate pe zone din camere, bratari (porti, tap-uri), plati cashless si app (opt-in).
2. **Prezice**: unde se umple in 15-30 de minute, din program, favorite si fluxuri.
3. **Echilibreaza**: alege cea mai ieftina actiune care muta exact cati oameni trebuie.
4. **Verifica**: masoara cine s-a mutat, cat a costat si invata ce merge.

| Retele | Festival |
| --- | --- |
| health check | densitate pe zone din senzori |
| least-connections | trimiti spre zona cea mai goala raportat la capacitate |
| weighted round-robin | imparti oamenii pe mai multe zone libere, dupa locul liber |
| circuit breaker | peste prag, nimeni nu mai e trimis acolo |
| rate limiting | porti si plecari dozate |
| IDS / anomaly detection | crowd pressure anormal sau val brusc: alerta la ops |
| thundering herd | toti merg in aceeasi zona libera; evitat prin tinte partiale |

### Catalogul de actiuni

| Actiune | Ce face | Cost | Cand |
| --- | --- | --- | --- |
| Timpi de asteptare | bar, toaleta, mancare, intrare, in app si pe panouri | 0 | mereu |
| Rute mai libere | drumul mai putin aglomerat spre o zona | 0 | mereu |
| Flash Boost Window | 10-15 minute de recompensa doar intr-o zona goala | mic | zona plina + zona libera aproape |
| Partner Reward | sponsorul plateste per vizita verificata prin tap pe bratara | platit de sponsor | activari de sponsor goale |
| Tombola | fiecare mutare = bilete pentru backstage, meet & greet, abonament | mic per om | cand reducerile mici nu ajung |
| Comanda la barul liber | comanda din app trimisa la barul cu coada mica | 0 | cozi la bar |
| Sosire devreme | bonus pentru sosire inainte de o ora sau la poarta libera | mic | cozi la intrare |
| Plecare esalonata | after-set pe scena 2 + reduceri 30 de minute + loc in autobuz mai tarziu | mediu | dupa headliner |
| Actiuni ops | deschide case sau porti, muta staff, schimba panouri | intern | oricand |
| Circuit breaker | blocheaza tot ce trimite spre o zona peste prag, alerta la ops | 0 | nivel Warning sau mai sus |

### Reguli de aur

- nu trimitem pe nimeni spre sau printr-o zona peste prag
- o actiune tinteste maxim \~20% din oamenii unei zone si se imparte pe mai multe zone libere
- maxim 2-3 notificari de om pe seara
- fara recompense cu alcool sub 18 ani; sub 16 ani doar date agregate, fara personalizare
- catre public, mesaje neutre, niciodata "pericol"; alertele merg doar la ops
- deciziile critice le confirma un om
- tintim doar miscari optionale: bar, mancare, toalete, scena 2, sosire, plecare

### De unde vin banii

- sponsorii platesc per vizita verificata (ca poarta eMAG, dar dinamic si masurat)
- licenta per festival sau pe sezon: NIBIRU merge din 16 iulie pana la 31 august
- vanzari mai mari la bar si mancare cand cozile scad
- operare mai sigura: staff mutat unde trebuie, la timp

### Ce nu e

- nu e o aplicatie noua: e un modul in app-ul Beach, Please!
- nu face recunoastere faciala si nu urmareste persoane identificabile

## Ce exista deja si diferentierea

Aproape toate solutiile gasite monitorizeaza si trimit mesaje. Niciuna nu alege singura recompense platite de sponsori, cu frane de siguranta si invatare din raspunsuri.

| Cine | Ce face | Ce luam de la ei |
| --- | --- | --- |
| [Crowd Connected](https://www.crowdconnected.com/downloads/Crowd-Connected-Return-to-Live-2021.pdf) (UK) | cod in app-ul oficial al festivalului: telefoanele devin senzori, mesaje pe locatie, vizite masurate la sponsori | intram ca modul in app-ul existent, nu ca app nou |
| [Outsight + Telenet, Tomorrowland](https://www.outsight.ai/insights/outsight-selected-for-entertainmentlabs-crowd-monitoring-challenge/) | LiDAR anonim pentru densitate + mesaje RBM direct in aplicatia de SMS, fara download | canal pentru cei fara app; senzori fara camere |
| [PwC Crowd Management Platform](https://www.pwc.de/en/public-sector/ai-and-mobile-solutions/pwc-crowd-management-platform.html) | date din telefoane, mesaje pe zone, analiza sosirilor si plecarilor | modulul de sosiri si plecari |
| [TU Delft, SAIL 2015](https://trid.trb.org/View/1495632) | dashboard din numaratoare, senzori Wi-Fi si GPS: numar de pietoni, viteze, fluxuri | dashboard-ul de ops |
| Seul dupa Itaewon ([numarare AI](https://biz.heraldcorp.com/article/10900052), [panouri LED](https://www.asiae.co.kr/en/article/2023102407133410000)) | CCTV cu AI care numara oameni pe unitate de suprafata, panouri LED, raspuns pe 4 niveluri | niveluri de alerta, panouri LED |
| [Hajj, Haase et al.](https://pubsonline.informs.org/doi/pdf/10.1287/opre.2018.1798) | fiecare grup are interval orar si ruta fixa, fluxuri intr-un singur sens | sloturi de plecare |
| [Drishti, 2026](https://arxiv.org/pdf/2606.05185) | YOLO pe camere, densitate fata de baseline, alerte pe niveluri, prognoza la 5 minute | pragurile la 2,5 / 3,5 / 5 deviatii standard |
| [INSINC, Stanford](https://dcmpx.remotevs.com/edu/stanford/web/PL/~balaji/papers/13INSINC.pdf) | recompense tip tombola ca sa mute navetisti din orele de varf | tombola |
| Parcuri de distractii ([Ticket Fairy](https://www.ticketfairy.com/blog/virtual-queues-smart-line-management-in-2026-tech-solutions-to-eliminate-waiting-at-events)) | anunturi despre cozi scurte ca sa imprastie vizitatorii | timpii de asteptare: prima unealta, gratuita |
| [App-ul Untold](https://apps.apple.com/nl/app/untold/id1019269879?l=en-GB) | program, harta, notificari inainte de artistii favoriti | in review-uri: toalete aglomerate, prea multe notificari |
| [App-ul Beach, Please!](https://apps.apple.com/mx/app/beach-please/id6517347898) | line-up si program personal din favorite | favoritele = prognoza gratuita |
| Bratari RFID ([Intellitix](https://www.intellitix.com/blog/rfid-pt2)) | tap la standuri, timp petrecut, ROI pentru sponsori | vizite verificate prin tap |

**Diferentierea noastra**

- bucla inchisa: vede, prezice, actioneaza si verifica singur, nu doar afiseaza
- recompense platite de sponsori, cu vizite verificate si cost per vizita
- frane de siguranta in algoritm: circuit breaker, plafoane, fara alcool la minori
- invata din cine a raspuns, nu presupune

**Ce spune cercetarea**

- Informatia intarziata produce supra-reactie colectiva si oscilatii. Ajuta mediile pe interval si recomandarile doar pentru o parte din oameni ([Krall et al.](https://arxiv.org/pdf/2105.11790)).
- Wi-Fi-ul numara prost: din cauza randomizarii MAC poti numara 1.200 de dispozitive cand sunt 90 ([brevet USPTO](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12604258)).
- Retelele mobile se satureaza la festivalurile mari ([The Guardian, prin PressReader](https://www.pressreader.com/usa/the-guardian-usa/20230826/282218015348150)).
- Push-ul a crescut rascumpararea cupoanelor cu 6% intr-un experiment de teren ([ISR 2024](https://pubsonline.informs.org/doi/abs/10.1287/isre.2021.0206)). La US Open, ofertele tintite au avut 32% click-through ([Airship](https://airship.com/customers/us-open)).

## Arhitectura si stack

Totul ruleaza pe laptopul de demo: simularea si safety-ul alimenteaza serverul, iar serverul decide si trimite pe WebSocket spre ecrane.

Arhitectura (diagrama e in PDF; aici in text):

- Simulare (`sim/`, Dev A) trimite starea zonelor la server; balancer-ul trimite boost-uri inapoi spre agentii simulati
- Safety (`vision/`, Dev C) trimite citiri la `POST /api/sensor`; nivelurile de alerta ajung la balancer (circuit breaker)
- Server FastAPI (`server/`, Dev D): stare si metrici (EWMA, prognoza 15 min, WebSocket 2 Hz), balancer, vizite si recompense
- Ecrane (`web/`, Dev B): `/ops` (dashboard), `/p` (telefon, prin tunel), `/sponsor`
- API LLM extern: scrie textele pentru boost-uri si ops, doar din fapte

### Drumul unui boost

1. Simularea (sau, intr-un pilot, senzorii reali) trimite starea zonelor; serverul o netezeste (EWMA) si prezice 15 minute inainte.
2. Balancer-ul gaseste zonele fierbinti, alege actiunea si oamenii tinta, cu regulile dure verificate inainte de orice trimitere.
3. LLM-ul scrie textul din fapte; daca nu raspunde in 2 s, pleaca template-ul.
4. Boost-ul ajunge pe WebSocket la telefoane, reale si simulate; acceptul sau refuzul se intoarce la balancer.
5. La sosire, tap-ul sau codul rotit confirma vizita: sponsorul o vede in `/sponsor`, iar balancer-ul isi actualizeaza statisticile.

### Porturi si tunel

- FastAPI pe `:8000` serveste API-ul, WebSocket-urile si pagina `/p` (export static din `web/`), deci un singur tunel acopera telefoanele
- `/ops` si `/sponsor` ruleaza local pe laptop (`:3000`) si nu au nevoie de tunel
- un singur Quick Tunnel catre `:8000`; QR-ul se genereaza din URL-ul lui

### Stack

| Parte | Alegere | De ce |
| --- | --- | --- |
| Backend | Python 3.12, FastAPI, uvicorn | WebSocket nativ; simularea si balancer-ul in acelasi proces |
| Simulare | NumPy vectorizat; JuPedSim doar optional, pentru iesiri | 31.000 de agenti la pas de 10 s, fara GPU |
| CV | OpenCV + LWCC (multimi dense) sau RF-DETR (multimi rare) | modele preantrenate, inferenta pe CPU, licente permisive |
| Frontend | Next.js + Tailwind; harta SVG + heatmap pe canvas | fara SDK de harti; `/p` merge pe orice telefon |
| Timp real | WebSocket, fara SSE, fara polling | Quick Tunnel nu suporta SSE si limiteaza cererile simultane |
| Expunere | Cloudflare Quick Tunnel + hotspot propriu | link public fara cont si fara domeniu |
| LLM | un model mic si rapid, prin API | doar texte scurte; template-uri de rezerva |
| Date | in memorie + fisiere JSON pentru scenarii | nimic de administrat in 24 de ore |

## Contracte de date (JSON)

Modulele vorbesc doar prin aceste 7 formate. Le blocati sambata la 10:30 si nu le schimbati fara sa anuntati echipa.

Conventii: `t` = secunde de la inceputul serii simulate, `clock` = ora afisata; metri, persoane/m², lei; ID-uri text scurte; coordonate in metri pe harta. Numele de sponsori sunt fictive (regulament: fara marci terte fara acord).

### 1. Zona (config, `shared/scenarios/saturday.json`)

```json
{
  "id": "stage_main",
  "name": "Scena Beach, Please!",
  "type": "stage",
  "polygon": [[120, 40], [380, 40], [380, 160], [120, 160]],
  "area_m2": 30000,
  "capacity_plan": 60000,
  "capacity_unstable": 120000,
  "servers": 0,
  "service_s": 0,
  "sponsor_id": null,
  "neighbors": [{"to": "food_court_a", "walk_s": 180, "width_m": 12}]
}
```

`type`: stage, bar, food, toilet, sponsor, gate, chill, path, exit. `capacity_plan` = suprafata × 2; `capacity_unstable` = suprafata × 4. Barurile si toaletele au `servers` si `service_s`.

### 2. Stare (backend catre dashboard, `/ws/dashboard`, de 2 ori pe secunda)

```json
{
  "t": 8460, "clock": "22:21", "seed": 42, "speed": 60,
  "zones": [
    {"id": "stage_main", "count": 41200, "density": 1.37, "load": 0.69, "wait_s": 0,
     "tier": "normal", "trend": 0.004, "pressure": 0.003}
  ],
  "boosts": [],
  "alerts": [],
  "metrics": {"peak_density": 3.1, "minutes_over_4": 0, "avg_wait_bar_s": 240,
              "exit_rate_ppm": 0, "moved_total": 5200, "reward_cost_lei": 8400,
              "sponsor_visits": 3100, "accept_rate": 0.12}
}
```

`load` = count / capacity\_plan. `tier`: normal, advisory, warning, critical.

### 3. Citire de senzor (vision sau alta sursa catre backend, `POST /api/sensor`)

```json
{"zone_id": "stage_main", "ts": 8455, "source": "cv", "count": 39800, "density": 1.33,
 "speed_var": 0.0012, "pressure": 0.0016, "confidence": 0.8}
```

`source`: cv, wristband, pos, app, sim.

### 4. Boost

```json
{
  "id": "b_0142", "type": "flash", "from_zones": ["bar_main_1"], "to_zone": "bar_east_2",
  "reward": {"label": "2 la 1 la limonada", "value_lei": 15, "sponsor_id": "sp_drinks", "alcohol": false},
  "starts_t": 8460, "expires_t": 9360, "targets": 340, "max_claims": 300, "claimed": 0,
  "status": "active", "reason": "bar_main_1 la 92%, bar_east_2 la 38%, 3 min de mers"
}
```

`type`: info, flash, partner, raffle, order\_route, arrival\_slot, exit\_slot, ops.

### 5. Eveniment de participant (telefon catre backend, `POST /api/event`)

```json
{"attendee_id": "a_7f3c", "type": "accept", "boost_id": "b_0142", "zone_id": "bar_main_1",
 "ts": 8471, "age_band": "18+"}
```

`type`: join, accept, decline, claim, checkin, leave. `attendee_id` e anonim, generat pe telefon. `age_band`: "<16", "16-17", "18+".

### 6. Alerta (safety catre dashboard)

```json
{"id": "al_0031", "zone_id": "stage_main", "tier": "warning", "score": 3.8,
 "reason": "densitate 4,3/m2 si crestere rapida (CUSUM)", "ts": 9120,
 "suggested": ["oprire boost-uri spre zona", "deschide iesirea E2", "panou: drum spre scena 2"],
 "needs_ack": true}
```

### 7. Sponsor

```json
{"id": "sp_drinks", "name": "Partener bauturi (fictiv)", "budget_lei": 20000, "cost_per_visit_lei": 3,
 "zones": ["bar_east_2", "sponsor_lounge"], "reward_types": ["flash", "partner"], "alcohol": false}
```

### Endpoint-uri

| Metoda | Cale | Ce face |
| --- | --- | --- |
| GET | /api/state | ultima stare |
| WS | /ws/dashboard | starea, de 2 ori pe secunda |
| WS | /ws/attendee/{id} | boost-urile unui participant |
| POST | /api/join | participant nou, din QR |
| POST | /api/event | accept, decline, claim, checkin |
| POST | /api/sensor | citire de la CV sau alta sursa |
| POST | /api/control | play, pauza, viteza, scenariu, balancer pornit sau oprit |
| POST | /api/ack/{alert\_id} | omul confirma o alerta |

## Simularea (digital twin)

Simulam o seara de sambata la festival, 18:00-03:00, pe un graf de zone cu \~31.000 de agenti (1 agent = 5 oameni, deci \~155.000 de oameni), rulata de 60 de ori mai repede.

### Model

- **Graf de zone, nu fizica continua.** Fiecare zona are suprafata, capacitate si vecini cu timp de mers si latime de drum. Pe harta, agentii se deseneaza aleator in poligonul zonei.
- **Agent:** grup de 2-5 prieteni care se misca impreuna, artisti favoriti, nevoi (sete, foame, toaleta) care cresc in timp, grupa de varsta, opt-in la app, tendinta de a accepta un boost, aversiune la aglomeratie.
- **Stari:** SOSESTE, SE PLIMBA, MERGE SPRE zona, LA SCENA, LA COADA, SERVIT, PLEACA.
- **Alegerea zonei** e probabilistica (softmax), nu "mereu cea mai buna"; altfel toti fac acelasi lucru deodata.
  - utilitate = favorit care canta acum + nevoie (bar, toaleta) + valoarea boost-ului acceptat - timp de mers - aglomeratie (peste \~3/m²) + zgomot
- **Mers:** viteza scade cu densitatea. Liber \~1,34 m/s (aproximativ, Weidmann), zero la \~5,4 persoane/m² ([Seyfried et al.](https://web3.arxiv.org/pdf/physics/0506170)). Varianta simpla: v = 1,34 × (1 - densitate / 5,4).
- **Cozi** la bar, mancare si toalete: c servere, timp de servire fix; asteptarea ≈ lungimea cozii / (c / timp de servire).
- **Iesire:** porti cu latime data; \~82 persoane pe minut pe metru ([Stockton](https://stockton.gov.uk/2i-crowd-dynamics)). Autobuzele de intoarcere pleaca din ora in ora intre 00:00 si 03:00.

### Parametri

| Parametru | Valoare | Sursa |
| --- | --- | --- |
| Oameni in ziua de varf | 155.000 | [Zile si Nopti](https://zilesinopti.ro/?p=867524) |
| Suprafata festivalului | \~22 ha | [Zile si Nopti](https://zilesinopti.ro/?p=867737) |
| Scene | 3: principala, The Essence, NIBIRU Arena | [Revista Biz](https://www.revistabiz.ro/se-deschide-beach-please-iar-apoi-se-deschide-si-nibiru-cea-mai-noua-statiune-de-pe-litoral/) |
| Densitate de planificare | 2 persoane/m² | [Stockton](https://stockton.gov.uk/2i-crowd-dynamics) |
| Prag de instabilitate | peste 4 persoane/m² | [Stockton](https://stockton.gov.uk/2i-crowd-dynamics) |
| Densitate la viteza zero | \~5,4 persoane/m² | [Seyfried et al.](https://web3.arxiv.org/pdf/physics/0506170) |
| Flux maxim de mers | la \~1,8 persoane/m² | [Seyfried et al. 2007](https://arxiv.org/pdf/physics/0702004v1) |
| Capacitate iesire | \~82 persoane/min pe metru | [Stockton](https://stockton.gov.uk/2i-crowd-dynamics) |
| Toalete | 1 la 100 femei; 1 la 500 barbati + 1 pisoar la 150 | [Purple Guide, prin Pembrokeshire](https://www.pembrokeshire.gov.uk/faq-planning-your-event/how-many-toilets-do-i-need-to-provide-for-my-outdoor-event) |
| Debit toaleta ecologica | \~50-60 utilizari/ora | [Ticket Fairy](https://www.ticketfairy.com/blog/toilets-showers-and-greywater-at-volume-festival-sanitation-at-scale.md) |
| Debit la bar | \~60-80 tranzactii/ora pe vanzator | [Tickts](https://tickts.co.uk/blog/how-to-set-up-manage-event-bar) |
| Debit stand de mancare | \~20-30 clienti/ora | [Ticket Fairy](https://www.ticketfairy.com/blog/vendor-slas-speed-hygiene-and-smiles-at-country-music-festivals.md) |
| Acceptare boost | 5-15% la start, apoi invatata | presupunere de pornire |
| Opt-in la app | 30-50% | presupunere, de validat cu organizatorii |

### Scenariul "Sambata" (seed 42, ore inventate pentru demo)

| Ora | Ce se intampla | Ce face sistemul |
| --- | --- | --- |
| 18:00 | se deschid portile, val de sosire | sloturi de sosire, trimite la poarta libera |
| 20:30 | pauza intre seturi pe scena principala | barurile de langa scena trec de 90%: Flash Boost la barurile din est |
| 21:30 | zona sponsorului aproape goala | Partner Reward |
| 22:00 | cald, sete | info: puncte de apa gratuita (exista deja pe teren) |
| 23:00 | headliner pe scena principala | nu muta pe nimeni de la headliner; doar info la toalete |
| 00:30 | headliner-ul termina: val de plecare | plecare esalonata: after-set pe scena 2, reduceri, autobuze mai tarzii |
| 00:45 | val periculos simulat la iesirea E1 | circuit breaker + alerta la ops |
| 03:00 | final | raport: metrici fara vs cu balancer |

Artistii din demo au nume fictive (Headliner A, B), daca organizatorii nu ne dau voie cu nume reale.

### Metrici (aceleasi, fara si cu balancer, acelasi seed)

- varful de densitate pe zona (persoane/m²)
- minute cu vreo zona peste 4/m²
- coada medie la bar si toalete (minute)
- varful de iesire (persoane/minut) si timpul pana se goleste festivalul
- oameni mutati, rata de acceptare, cost recompense (lei), vizite verificate la sponsori, cost per om mutat

### Sfaturi de implementare

- NumPy vectorizat: vectori pentru zona curenta, tinta, timp ramas si nevoi; fara obiect Python per agent.
- Un pas = 10 secunde simulate; starea pleaca spre dashboard la fiecare 0,5 secunde reale.
- Seed fix: aceeasi poveste la fiecare rulare. Doua simulari in paralel (fara si cu) pentru split screen.
- Optional, doar pentru iesire: JuPedSim simuleaza fizic stramtorile ([PyPI](https://pypi.org/project/jupedsim)), daca ramane timp.

## Balancer: algoritm si pseudocod

La fiecare pas, balancer-ul cauta zonele care se umplu in urmatoarele 15 minute. Trimite cea mai ieftina actiune unui grup limitat de oameni si ii imparte pe mai multe zone libere.

### Pasi

1. Netezeste densitatea (EWMA), ca sa nu reactioneze la zgomot.
2. Prezice incarcarea peste 15 minute: program + favorite + fluxul curent.
3. Zona devine fierbinte peste 0,85 si ramane asa pana scade sub 0,75 (histerezis).
4. Zone reci: sub 0,5, la maxim 5 minute de mers, pe drumuri fara zone fierbinti sau in alerta.
5. Cati oameni trebuie mutati: N = (incarcare prezisa - 0,75) × capacitate.
6. Pentru fiecare actiune: probabilitatea de acceptare p (invatata) si costul c.
7. Cate tinte: k = min(N / p, 20% din zona, buget / c).
8. Imparte k pe zonele reci dupa locul liber (weighted least-connections).
9. Alege tintele: din zona fierbinte, opt-in, fara favorit pe scena acum, sub limita de notificari, cu recompensa potrivita varstei.
10. Trimite, apoi masoara accept, claim si cat a scazut zona. Opreste cand s-a atins tinta sau zona rece trece de 0,7.

### Pseudocod

```text
la fiecare pas t:
  pentru fiecare zona z:
    dens[z]   = ewma(dens[z], citire[z], alfa = 0.3)
    prezis[z] = dens[z] + flux_net[z] * 15min + val_din_program[z](t .. t + 15min)
    load[z]   = prezis[z] * suprafata[z] / capacitate_plan[z]

  blocate   = { z : tier[z] >= WARNING }                    # circuit breaker
  fierbinti = { z : load[z] > 0.85 sau (era fierbinte si load[z] > 0.75) }

  pentru fiecare h din fierbinti, in ordinea load descrescator:
    N    = (load[h] - 0.75) * capacitate_plan[h]
    reci = { c : load[c] < 0.5, mers(h, c) <= 5min, drum(h, c) evita blocate si fierbinti }
    daca reci e gol: alerta_ops(h, "fara zona libera"); treci mai departe
    actiune = argmax_a ( p_esantionat[a, context] * efect[a] - cost[a] )   # Thompson sampling
    k = min( ceil(N / p[actiune]), 0.2 * oameni[h], buget[actiune] / cost[actiune] )
    pentru fiecare c din reci:
      k_c   = k * loc_liber[c] / suma(loc_liber)
      tinte = oameni din h cu opt_in, fara favorit acum, notificari_azi < 3,
              varsta compatibila cu recompensa, alesi aleator pana la k_c
      trimite boost(tinte, spre = c, expira = 15min, max_claims = k_c)

  pentru fiecare boost activ b:
    daca load[b.de_la] <= 0.75 sau load[b.spre] >= 0.7 sau b a expirat: opreste b
    actualizeaza Beta(acceptari + 1, refuzuri + 1) pentru (b.tip, context)

  10% din oameni = grup de control: nu primesc nimic, ca sa masuram efectul real
```

### Invatare

- Fiecare tip de actiune are o distributie Beta(acceptari + 1, refuzuri + 1) pe context: ora, zona, distanta.
- Thompson sampling: tragi un p din fiecare Beta si alegi actiunea cu cel mai bun p × efect - cost. Actiunile noi sunt explorate singure.
- Grupul de control arata cati s-ar fi mutat oricum; efectul real e diferenta.

### Garduri

- nicio tinta spre sau prin zone blocate
- k ≤ 20% din zona, mai multe zone tinta, oprire la tinta
- maxim 3 notificari pe om pe seara, minim 30 de minute intre ele
- recompense cu alcool doar la 18+; sub 16 ani nimic personalizat
- actiunile la nivel critical asteapta confirmarea unui om
- LLM-ul doar scrie textul si explica; toate numerele vin din motor

### Explicatia pentru ops

Template completat de motor, reformulat de LLM: "\[ora\] \[zona\] la \[X\]% si creste. Propun \[actiune\] spre \[zone\], \[k\] oameni, cost estimat \[lei\], efect estimat -\[N\] oameni in 10 minute. Motiv: \[motiv\]."

## Senzori si safety

Modulul transforma video si alte semnale in densitate pe zone, detecteaza valurile periculoase si frauda la recompense, si da nivelul de alerta pe fiecare zona.

### Ce intra, ce iese

- Intrari: video (NIBIRU are deja peste 150 de camere), densitatea din simulare, tap-uri de bratara, tranzactii cashless, evenimente din app.
- Iesiri: `SensorReading` pe zona (densitate, varianta vitezei, presiune) si `Alert` cu nivel si motiv.

### Pipeline CV

1. Video: cate un cadru la fiecare 0,5-1 secunde.
2. Masca pe zona: poligonul zonei, desenat o data peste cadru.
3. Numarare:
   - multimi rare: detectie de persoane cu RF-DETR (Apache 2.0); YOLO (Ultralytics) doar daca repo-ul e open-source sub AGPL
   - multimi dese: harta de densitate cu LWCC, care are CSRNet si DM-Count preantrenate si poate intoarce harta de densitate ([PyPI](https://pypi.org/project/lwcc/))
4. Din pixeli in metri: omografie din 4 puncte cunoscute pe sol, cum face Drishti cu camerele ([Drishti](https://arxiv.org/pdf/2606.05185)). Fara calibrare: un factor aproximativ pe zona.
5. Miscare: flux optic Farneback (OpenCV), apoi varianta vitezelor pe zona.
6. Crowd pressure = densitate × varianta vitezelor ([Helbing et al.](https://arxiv.org/pdf/1309.1609)).
7. Trimite `SensorReading` la backend.

### Niveluri de alerta

| Nivel | Cand | Ce se intampla |
| --- | --- | --- |
| normal | sub toate pragurile | nimic |
| advisory | scor ≥ 2,5 sau densitate peste 3/m² | evidentiere pe dashboard |
| warning | scor ≥ 3,5, densitate peste 4/m² sau crestere rapida (CUSUM) | circuit breaker: zero boost-uri spre zona, info de redirectionare, ops anuntat |
| critical | scor ≥ 5, presiune anormala sau densitate peste 5/m² | ops confirma actiunile (iesiri, panouri, staff); nimic automat catre public |

Scorul = abaterea fata de baseline-ul mobil al zonei (ultimele 30 de minute), in deviatii standard; pragurile 2,5 / 3,5 / 5 sunt cele din Drishti. Pragul de 4/m² vine de la [Stockton](https://stockton.gov.uk/2i-crowd-dynamics). Helbing raporteaza turbulenta peste \~0,02/s²; noi folosim presiunea relativ la baseline, pentru ca valoarea absoluta depinde de calibrare. Un nivel scade abia dupa 2 minute sub prag.

### Detectii

- z-score robust fata de baseline mobil: mediana si MAD, ca varfurile sa nu strice baseline-ul
- CUSUM pe crestere: prinde un val care urca constant, inainte sa treaca pragul
- unde stop-and-go: oscilatii ale vitezei medii; la Hajj 2006 au aparut cu peste 30 de minute inainte ([Helbing et al.](https://arxiv.org/pdf/1309.1609))
- nivelul final = maximul dintre reguli, cu motivul scris in alerta

### Anti-frauda la recompense

| Semnal | Regula |
| --- | --- |
| Impossible travel | acelasi ID revendica in doua zone mai departe decat se poate merge in timpul scurs |
| Rafala | prea multe revendicari intr-un minut fata de cati oameni au primit boost |
| Duplicat | acelasi cod folosit de doua ori |
| Prea rapid | claim la cateva secunde dupa accept, cand drumul dureaza minute |
| Farming | acelasi om intra si iese din zone doar ca sa prinda boost-uri |

Tehnic: reguli + scor; optional Isolation Forest pe (revendicari pe ora, distanta, timp intre accept si claim). In productie: tap pe bratara (NFC) si coduri care se schimba la 30 de secunde.

### Limite cunoscute

- Noaptea si cu lumini de scena, CV-ul pierde. In Drishti, decoratiunile de deasupra au scazut detectia cu \~14% in doua zone ([Drishti](https://arxiv.org/pdf/2606.05185)). Combinam cu bratari si cashless.
- Camerele trebuie calibrate: Drishti a avut nevoie de \~45 de minute pentru 20 de camere.
- Wi-Fi-ul nu e o sursa buna, din cauza randomizarii MAC.

### Surse primare de citit

- CSRNet, Li, Zhang, Chen, CVPR 2018 ([cod](https://github.com/leeyeehoo/CSRNet-pytorch))
- DM-Count, Wang et al., NeurIPS 2020 ([cod](https://github.com/cvlab-stonybrook/DM-Count))
- Helbing, Johansson, Al-Abideen, "Dynamics of crowd disasters", 2007 ([arXiv](https://arxiv.org/pdf/physics/0701203)) si sinteza din [arXiv 1309.1609](https://arxiv.org/pdf/1309.1609)
- Drishti AI-Event Guardian, 2026 ([arXiv](https://arxiv.org/pdf/2606.05185))
- LWCC ([PyPI](https://pypi.org/project/lwcc/))

## Demo si pitch

In 4 minute aratam aceeasi seara de festival fara si cu MOVE, PLEASE!, boost-uri live pe telefoanele juratilor si o alerta care opreste sistemul la timp.

### Pitch de 20 de secunde (il stie toata echipa)

"Beach, Please! a avut 155.000 de oameni intr-o zi. Noi facem un load balancer pentru oameni: vedem unde se aglomereaza, prezicem unde se umple in 15 minute si mutam 5-10% din lume cu recompense platite de sponsori. Nu trimitem pe nimeni intr-o zona periculoasa. Uitati, ruleaza acum."

### Script de 4 minute

| Timp | Cine | Ce arata | Ce spune |
| --- | --- | --- | --- |
| 0:00-0:30 | prezentatorul | cifrele Beach, Please! | 155.000 intr-o zi, cozi, valul de dupa headliner; peste 4/m² multimea devine instabila |
| 0:30-1:30 | prezentatorul + operatorul | split screen: aceeasi seara fara si cu | varful scade, cozile scad, iesirea se intinde; cifrele pe ecran |
| 1:30-2:30 | prezentatorul | QR pe ecran, juratii primesc boost | "Accepti?"; harta se actualizeaza cu ei |
| 2:30-3:10 | Dev C sau prezentatorul | val simulat la iesire | warning, circuit breaker, alerta la ops cu explicatie |
| 3:10-4:00 | prezentatorul | vizite verificate, cost per vizita | cine plateste, modul in app-ul Beach, Please!, cerere: pilot pe sezonul NIBIRU 2027 |

### Reguli de demo

- seed fix, scenariul pornit dintr-un buton, fara improvizatii
- video de backup inregistrat duminica la 06:30
- hotspot propriu; iPhone si Android testate pe link-ul public
- QR mare pe ecran, link scurt scris sub el
- un telefon de-al nostru pregatit pentru juratul care nu poate scana

### Slide-uri (dupa modelul UniPulse)

Deck-ul UniPulse merge pentru ca are fundal inchis, o singura culoare de accent, titluri de doua randuri, o idee pe slide si capturi reale din aplicatie; il folosim ca model, cu brandul nostru.

| # | Slide | Pe ecran |
| --- | --- | --- |
| 1 | Problema | 155.000 de oameni intr-o zi, cu sursa; harta cu o zona rosie |
| 2 | Solutia | MOVE, PLEASE! intr-o fraza + captura din `/ops` |
| 3 | Cum functioneaza | masuram, prezicem, mutam, verificam: 4 pasi cu capturi |
| 4 | Siguranta | circuit breaker si niveluri, captura cu o alerta |
| 5 | Validare | sondajul (n din 20) si rezultatul simularii, cu nota de onestitate sub fiecare cifra |
| 6 | Business si pasul urmator | cine plateste, pilot pe NIBIRU 2027, QR mare "Scaneaza si incearca acum" + link scurt |

- capturile se fac duminica dimineata, din aplicatia reala; nicio captura cu ceva ce nu exista
- maxim un slide la 30-40 de secunde, cum cere si skill-ul de pitch

### Intrebari si raspunsuri

| Intrebare | Raspuns scurt |
| --- | --- |
| Chiar se misca oamenii pentru o reducere? | INSINC (Stanford) a mutat navetisti din orele de varf cu tombole; noi avem nevoie de 5-10% si invatam din raspunsuri |
| De unde aveti date in realitate? | bratari la porti, cashless (Festipay), 150+ camere, app-ul existent cu favorite; pornim cu ce aveti |
| Nu e periculos sa muti oameni? | circuit breaker: nimeni spre sau prin zone peste prag, maxim 20% dintr-o zona, actiunile critice le confirma un om |
| Daca toti merg in aceeasi zona libera? | tinte partiale, pe mai multe zone, oprire la tinta; cercetarea pe navigatie arata ca asa se evita oscilatiile |
| GDPR? Minori? | opt-in, ID-uri anonime, doar numaratori, fara recunoastere faciala; fara alcool sub 18, nimic personalizat sub 16 |
| Daca pica reteaua mobila? | panouri LED, anunturi, staff, RBM/SMS; app-ul arata ultimele informatii si offline |
| Cine plateste? | sponsorii, per vizita verificata (ca poarta eMAG, dar dinamic), plus vanzari mai mari la bar |
| Cum masurati efectul real? | grup de control de 10% care nu primeste nimic |
| De ce nu doar un app cu harta? | harta informeaza; noi actionam, masuram si invatam |
| Ce face AI-ul exact? | CV pentru densitate, invatarea recompenselor, LLM pentru mesaje si explicatii; numerele vin din motor |
| Cat costa sa-l rulezi? | ruleaza pe ce exista (camere, bratari, app); costul principal sunt recompensele, platite de sponsori |

### Ce predam duminica 10:00-11:00

- link la prototip (Cloudflare Tunnel) + repo + video de 2 minute
- README: ce face, cum rulezi, librarii, componente open-source, dataseturi, tool-uri AI si ce parti a scris AI-ul (obligatoriu)
- cele 6 slide-uri din sectiunea Slide-uri

## Echipa si cele 24 de ore

Suntem 4, fiecare cu modulul lui: modulele sunt separate si pornesc cu date false, ca fiecare sa poata lucra singur.

### Cine face ce

| Cine | Ce face | Folder |
| --- | --- | --- |
| Dev A | simulare + balancer | `sim/` |
| Dev B | dashboard `/ops`, pagina de telefon `/p`, ecranul `/sponsor` | `web/` |
| Dev C | safety: CV, anomalii, anti-frauda | `vision/` |
| Dev D | server si integrare (laptopul de demo), texte LLM, portal sponsori, sondaj, slide-uri si video | `server/` |

Dev D tine si partea de produs: portalul de sponsori, textele boost-urilor, recompensele fictive si pitch-ul.

Pitch-ul il poate tine oricine: scriptul din sectiunea Demo e fix, iar partea de safety (40 de secunde) o poate prezenta cine a construit-o.

### Cum lucram fara sa ne calcam pe picioare

- un repo, cate un folder pe persoana: `sim/`, `vision/`, `web/`, plus `shared/` cu contractele JSON
- contractele se blocheaza sambata la 10:30; orice schimbare se anunta tuturor
- fiecare modul porneste cu date false: frontend din `shared/mock_state.json`, safety trimite citiri false, simularea merge fara balancer
- Dev D e integratorul si are laptopul de demo; integrari la 14:00, 18:00, 23:00
- branch pe persoana, PR-uri mici, fara refactor dupa 23:00
- toti dau agentului AI acelasi brief (sectiunea Brief pentru agentii AI)

### Timeline

| Ora | Ce facem | Gata cand |
| --- | --- | --- |
| Sam 08:00-10:00 | check-in, deschidere, intrebarile catre organizatori | stim harta, capacitatile, daca avem voie cu QR |
| 10:00-10:30 | repo, contracte, mock-uri, roluri | toti ruleaza ceva local |
| 10:30-14:00 | simularea ruleaza, harta coloreaza zonele, safety numara pe un video | dashboard cu date false |
| 14:00 | integrarea 1 | harta arata simularea live |
| 14:00-18:00 | balancer, boost pe telefon, accept/refuz, niveluri de alerta | un boost ajunge pe telefon si muta agenti |
| 18:00 | integrarea 2 | bucla completa: masuram, prezicem, mutam, verificam |
| 18:00-23:00 | split screen, metrici, portal sponsori, texte LLM, anti-frauda, circuit breaker | demo intern de 4 minute merge cap-coada |
| 23:00 | integrarea 3 + primul demo intern | lista de buguri |
| 23:00-06:00 | polish, scenarii, buguri; somn pe ture de 2 ore | nimic nou dupa 06:00 |
| 06:00 | feature freeze |  |
| 06:30 | video de backup | video de 2 minute |
| 07:00-09:00 | pitch-ul repetat de 5 ori, cu cronometru | sub 4 minute |
| 09:00-11:00 | README, lista AI si librarii, slide-uri, predare | link trimis inainte de 11:00 |
| 11:00-13:00 | demo-uri |  |

Din kitul de workshop se adauga: la 10:00 `docs/LOG.md` pe hook, `.gitattributes`, `docs/CRITERIA.md` si `docs/BRIEF.md`; intre 15:00 si 17:00 sondajul de validare; la 23:00 si la 05:00 review cu skill-ul jury-review; la fiecare schimb de tura, un handoff; la 06:00 skill-ul hackathon-pitch, iar de la 07:00 repetitiile in modul juriu simulat.

### Daca ramanem in urma

- 18:00 fara bucla completa: taiem CV-ul si portalul de sponsori
- 23:00 fara split screen: aratam doar varianta cu sistemul, comparata cu un baseline calculat dinainte
- 03:00 cu buguri in demo: inghetam scenariul care merge si nu mai atingem nimic

### Cand vin juratii la masa

Juratii aleg cele 11 finaliste in timpul build-ului, deci de la 14:00 avem mereu ceva de aratat: harta live dupa 14:00, bucla completa dupa 18:00, plus pitch-ul de 20 de secunde.

### Experimentul mic (bonus)

Sambata la cina, daca organizatorii permit: 10-20 de participanti scaneaza QR-ul, primesc un boost spre zona cu gustari, iar noi masuram cati accepta si cati ajung (check-in cu cod).

## Riscuri si rezolvari

Fiecare risc are deja raspunsul pregatit: primul tabel e pentru design si Q&A, al doilea pentru cele 24 de ore si demo.

### In lumea reala (si la Q&A)

| Risc | Ce facem |
| --- | --- |
| Toti merg in aceeasi zona libera (oscilatie) | tintim max 20% dintr-o zona, impartim pe mai multe zone, ne oprim la tinta, histerezis 0.85/0.75, decidem pe prognoza la 15 min |
| Trimitem oameni spre pericol | circuit breaker: nicio ruta spre sau prin zone peste warning; doar mutari optionale; actiunile critice le confirma un om |
| Nu accepta nimeni | recompensele se invata (Thompson sampling), tombola ca la INSINC, ne trebuie doar 5-10%; dovada sociala ("120 de oameni au mers deja") |
| Prea multe notificari | opt-in, max 2-3 pe seara, minim 30 min intre ele, niciodata in timpul artistului favorit |
| Frauda: revendicari fara deplasare, du-te-vino pentru premii | tap pe bratara sau cod rotit la 30 s, impossible travel, cooldown, plafon pe persoana, Isolation Forest pe tipare |
| Minori | grupa de varsta din bilet; fara alcool sub 18; sub 16 doar agregat, fara personalizare |
| GDPR | opt-in, ID anonim, doar numaratori; cadrele video procesate pe loc si sterse; fara recunoastere faciala |
| CV gresit noaptea, la ploaie, cu ocluzii | fuziune cu bratari, cashless si Wi-Fi; incredere pe fiecare citire; incredere mica inseamna actiuni mai blande |
| Wi-Fi: MAC-uri randomizate | nu numaram dupa MAC; folosim doar trendul pe access point |
| Reteaua mobila cade | rezerva: ecrane LED, anunturi, staff pe statii, SMS; pagina arata ultimele date si offline |
| Sponsorul nu vede valoare | vizite verificate prin tap, cost per vizita, grup de control de 10% care arata efectul real |
| Operatorii nu au incredere in "cutia neagra" | fiecare actiune vine cu explicatie si se poate anula; jurnal complet |
| Urgenta sau evacuare | modul evacuare: opreste toate recompensele, arata doar rutele din planul oficial, nu concureaza cu anunturile oficiale |
| Ploaie | scenariu "ploaie" in simulare: lumea fuge sub acoperis; boost spre zonele acoperite cu loc |
| Valul de la final si transportul | iesire esalonata: after-set pe scena 2, reduceri, sloturi de autobuz |
| Layout nou in fiecare an | graful de zone se genereaza din harta; recalibrare in prima ora |

### La hackathon si in demo

| Risc | Ce facem |
| --- | --- |
| Wi-Fi-ul de la eveniment cade sau blocheaza WebSocket | hotspot propriu; totul ruleaza local pe laptopul de demo |
| Quick Tunnel: max 200 de cereri simultane (apoi 429), fara SSE, URL nou la fiecare repornire | doar WebSocket, o conexiune pe telefon, fara polling; QR generat din URL-ul curent si afisat pe dashboard; nu repornim tunelul in timpul demo-ului |
| iPhone: fara vibratie in niciun browser; tab-urile din fundal se suspenda | pe iOS: sunet deblocat de tap-ul pe "Intra", ecran care clipeste, titlu care se schimba; wake lock la tap, reluat la `visibilitychange`; mesaj "tine pagina deschisa" |
| Android: vibratia cere intai o interactiune | butonul "Intra in festival" face si deblocarea |
| Simularea e lenta | 1 agent = 5 oameni, NumPy vectorizat, pas de 10 s; profilare inainte de 14:00; la nevoie 1 agent = 10 |
| Split screen dubleaza CPU-ul | varianta "fara" se precalculeaza si se reda din fisier |
| LLM-ul pica sau e lent | template-uri de rezerva, timeout 2 s, texte precalculate pentru scenariu |
| LLM-ul inventeaza cifre | primeste doar fapte structurate; verificam ca cifrele din text sunt cele din motor; alertele critice folosesc doar template-uri |
| CV-ul nu se instaleaza (torch, CUDA) | inferenta pe CPU, un cadru la 2 s ajunge; vineri verificam instalarea pe laptopuri |
| Conflicte de merge | contracte fixe, foldere separate, un integrator, integrari la ore fixe |
| Demo-ul pica pe scena | seed fix, buton de reset, scenariu dintr-un buton, video de backup |
| Oboseala | ture de somn dupa 23:00, freeze la 06:00 |
| Juratii nu scaneaza QR-ul | trei telefoane de-ale noastre deja intrate; utilizatorii simulati umplu restul |
| Curent | prelungitor, incarcatoare, powerbank-uri |
| Daltonism | nivelurile au si eticheta, si iconita, nu doar culoare |

### Licente, date si reguli

- Ultralytics YOLO e AGPL-3.0: gratuit doar daca tot proiectul e open-source sub AGPL; pentru uz intern sau comercial cere Enterprise License ([Ultralytics](https://www.ultralytics.com/license)). La hackathon: repo public sub AGPL sau detector cu licenta permisiva
- RF-DETR (Roboflow): Apache 2.0 pentru marimile Nano-Large, deci bun pentru licenta interna de €1.000 ([licente RF-DETR](https://roboflow.com/model-licenses/rf-detr))
- LWCC e MIT, dar licentele modelelor din el (CSRNet, DM-Count etc.) se mostenesc; face doar inferenta ([LWCC](https://pypi.org/project/lwcc/))
- greutatile antrenate pe dataseturi de cercetare (ShanghaiTech) le listam in README si le verificam inainte de orice uz comercial
- GDPR: dupa ghidul EDPB 3/2019, GDPR se aplica cand persoanele pot fi identificate, iar numararea simpla e mult mai putin intruziva decat biometria ([EDPB 3/2019](https://www.edpb.europa.eu/sites/default/files/files/file1/edpb_guidelines_201903_video_devices_en.pdf))
- AI Act art. 5(1)(h) interzice identificarea biometrica la distanta, in timp real, in spatii publice, pentru aplicarea legii; noi nu identificam pe nimeni ([art. 5](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5))
- tehnic: [limitele Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/), [vibratia pe iOS](https://caniuse.com/mdn-api_navigator_vibrate), [wake lock](https://caniuse.com/wake-lock)
- regulile Hackstage: niciun cod inainte de sambata 10:00 (commit-urile incep atunci), date fictive in tool-urile AI, nume si marci doar cu permisiune, continutul generat cu AI marcat

### Idei noi din cercetare

- la Beach, Please! 2026 toate cumparaturile se fac doar cu bratara reincarcabila, deci tranzactiile pe minut la fiecare bar sunt un senzor de coada gata facut ([Beach, Please!](https://account.beach-please.ro/))
- Orange a avut peste 128.000 de utilizatori conectati la Beach, Please! si un Wi-Fi cu peste 17.000 de utilizatori unici: telefoanele sunt online, iar Wi-Fi-ul poate fi si senzor (clienti pe access point), si canal (captive portal) ([revistabiz](https://www.revistabiz.ro/cea-mai-rapida-retea-din-romania-si-a-demonstrat-din-nou-performanta-la-cele-mai-mari-evenimente-ale-verii/))
- 359 de cazuri medicale doar in ziua 3: densitatea pe coridoarele echipajelor medicale devine o metrica separata, iar medicii primesc rute prin zone libere ([bilantul zilei 3](https://www.orange.ro/info/news/zf/article/bilantul-dupa-treia-zi-beach-please-359/2988732))
- dupa festival, garile au fost aglomerate si trenurile pline, cu intarzieri: iesirea esalonata include si transportul ([Stirile ProTV](https://stirileprotv.ro/stiri-despre/please/))
- au fost nopti cu ploaie: scenariul "ploaie" intra in demo ca al doilea scenariu

## Checklist

Ce facem pana vineri seara (fara cod de proiect, doar pregatire permisa de regulament), sambata dimineata si duminica.

### Pana vineri seara

- toti citesc playbook-ul; fiecare stie ce modul are (Dev A-D)
- grup comun de chat; repo-ul il cream abia sambata la 10:00
- pe fiecare laptop: Python 3.12, Node LTS, git, agentul AI (Claude Code, Cursor sau ce folositi) configurat
- `cloudflared` instalat si testat cu un server de proba: `python -m http.server 8000`, apoi `cloudflared tunnel --url http://localhost:8000`
- librariile instalate si verificate: fastapi, uvicorn, numpy, opencv-python, lwcc sau rfdetr (greutatile descarcate dinainte)
- cheie API pentru LLM, cu limita de buget setata; cheia sta in `.env`, niciodata in repo
- 2-3 clipuri video cu multimi, cu licenta libera (de ex. Pexels), notate pentru README
- schita hartii festivalului fictiv: 12-16 zone, capacitati, vecini, timpi de mers (schitele sunt permise)
- lineup fictiv si orar pentru scenariul "Sambata" si pentru scenariul "ploaie"
- textele boost-urilor si 3-4 sponsori fictivi (Dev D)
- intrebarile pentru organizatori scrise: harta, capacitati, nume reale, QR, cand trec juratii
- hotspot testat pe telefonul cu cele mai multe date
- de adus: prelungitor, incarcatoare, powerbank-uri, cabluri, adaptor HDMI/USB-C, casti
- somn bun vineri noaptea

Din kitul de workshop:

- Claude Code instalat si pornit o data, acasa, nu pe Wi-Fi-ul evenimentului; cine nu are plan platit: Codex CLI cu un cont ChatGPT
- cele 3 skill-uri (project-log, jury-review, hackathon-pitch) citite de toti; sambata la 10:00 intra in `.claude/skills/` din repo, ca sa le aiba toata echipa prin git
- optional, pe laptopul de demo: Playwright MCP sau Claude in Chrome, ca agentul sa poata testa pagina `/p`
- cele doua intrebari de sondaj notate pe telefon

### Sambata dimineata (08:00-10:30)

- check-in pana la 09:30; masa cat mai aproape de priza
- intrebarile catre organizatori, raspunsurile notate in playbook
- 10:00: repo, foldere, playbook-ul exportat ca Markdown in `docs/playbook.md`, contractele in `shared/`, `mock_state.json`, brief-ul in `CLAUDE.md`
- 10:30: fiecare ruleaza modulul lui cu date false

### Pe parcurs

- integrari la 14:00, 18:00, 23:00; commit-uri dese, mici
- jurnalul "AI folosit" (tool, pentru ce, ce parti a generat), completat pe loc: e obligatoriu la predare
- capturi si clipuri scurte pentru video si slide-uri
- apa, mancare, pauze scurte

### Duminica

- 06:00 freeze; 06:30 video de backup; 07:00-09:00 repetitii cu cronometru
- README: ce face, cum rulezi, librarii, componente open-source, dataseturi, tool-uri AI, partile generate de AI
- repo privat cu acces de citire pentru juriu si organizatori, sau public (obligatoriu sub AGPL daca folosim YOLO)
- 10:00-11:00 predare: link prototip + repo + video + slide-uri
- inainte de demo: laptop la priza, hotspot si tunel pornite, QR pe ecran, telefoanele noastre intrate, notificarile laptopului oprite, browser pe full screen, zoom verificat pe proiector
- dupa eveniment: stergem materialele confidentiale primite de la organizatori

* laptopul de demo ramane pornit, cu tunelul activ, pana la premiere: linkul predat nu mai merge cand se inchide laptopul; in predare punem si video-ul

## Brief pentru agentii AI

Sambata la 10:00 copiem textul de mai jos in `CLAUDE.md` (sau in regulile Cursor), ca toti agentii sa lucreze dupa aceleasi reguli; e in engleza pentru ca si codul e in engleza.

```
# MOVE, PLEASE! - real-time crowd load balancer for festivals (Hackstage 2026)

## What we build
One simulated festival evening, run twice (without / with our system), showing:
- live map of zones: density, queues, alert tier
- balancer that sends optional incentives (boosts) to a small share of attendees
- phone page opened from a QR code (no install), boosts over WebSocket
- safety: density from video, crowd pressure, alert tiers, anti-fraud
- sponsor view: verified visits, cost per visit

## Hard rules (never break)
1. Never route anyone to or through a zone with tier >= warning.
2. A boost targets at most 20% of a zone's people, split across several cold zones.
3. Max 3 notifications per attendee per evening, at least 30 min apart, opted-in users only.
4. No alcohol rewards for age_band "<16" or "16-17"; no personalization for "<16".
5. Public text never mentions danger; neutral wording only.
6. The LLM only writes text from structured facts; every number it outputs must come from the engine. Critical alerts use templates only.
7. Fictional people, artists, sponsors and festival names unless organizers approved real ones. No real personal data in prompts.
8. Deterministic demo: seed 42, scenarios in shared/scenarios/.

## Repo layout (edit only your folder; announce changes to shared/)
sim/     simulation + balancer (Python, NumPy)                 owner: Dev A
vision/  CV density, pressure, tiers, anti-fraud                owner: Dev C
server/  FastAPI: REST + WebSockets, serves /p, glues modules   owner: Dev D
web/     Next.js + Tailwind: /ops, /sponsor, /p (phone)        owner: Dev B
shared/  contracts.md, mock_state.json, scenarios/
docs/    playbook.md (exported from the team playbook)

## Contracts
shared/contracts.md: Zone, State, SensorReading, Boost, AttendeeEvent, Alert, Sponsor.
Endpoints: GET /api/state, WS /ws/dashboard (2 Hz), WS /ws/attendee/{id},
POST /api/join, /api/event, /api/sensor, /api/control, /api/ack/{alert_id}

## Key parameters
- 1 agent = 5 people, ~31,000 agents, sim step 10 s, broadcast every 0.5 s
- walking speed v = 1.34 * (1 - rho / 5.4) m/s
- hot zone: load > 0.85 (off at 0.75); cold zone: load < 0.5 within 5 min walk
- EWMA alpha 0.3; 15-min forecast; 10% control group
- tiers: density 3 / 4 / 5 per m2 + robust z-score (median/MAD) 2.5 / 3.5 / 5; 2-min hysteresis

## Tech
- Python 3.12, FastAPI, uvicorn, NumPy, OpenCV; CV with LWCC (dense) or RF-DETR (sparse)
- WebSockets only, no SSE (the quick tunnel does not support it), no polling
- /p is statically exported from web/ and served by FastAPI on :8000, so one quick tunnel to :8000 covers all phones; /ops and /sponsor run locally on :3000
- Next.js + Tailwind, SVG map + canvas heatmap, no map SDK
- Phone page must work on iOS Safari: no vibration there; sound after first tap, screen flash, wake lock

## How we work
- small PRs on your own branch; Dev D (integrator) merges at 14:00, 18:00, 23:00
- tests for hard rules 1-4 before anything fancy
- every AI tool and AI-generated part goes in AI_USAGE.md (required at submission)
- simple, readable code; comment non-obvious choices
```

### Primul prompt pe modul

Fiecare prompt are piesele din workshop: Context, Goal, Constraints, Done means, Format si Why. Cea mai importanta e Done means: fara ea, agentul se opreste cand i se pare lui.

**Simulare (Dev A)**

```
Context: read CLAUDE.md, shared/contracts.md and the "Simularea" section of docs/playbook.md. I own sim/.
Goal: sim/ runs the scenario in shared/scenarios/saturday.json with ~31,000 agents as NumPy arrays and emits a State (as in contracts.md) every 10 s of simulated time. No balancer yet.
Constraints: Python 3.12 + NumPy only; deterministic with seed 42; edit only sim/.
Done means: python -m sim.run --scenario saturday --minutes 60 finishes in under 30 s on this laptop and prints the peak density per zone; pytest sim/ passes (State schema + identical output twice with seed 42).
Format: give me the plan in 5 lines first and ask me up to 5 questions if anything is missing.
Why: the jury scores what really runs, and the split screen must look the same every time.
```

**Balancer (Dev A)**

```
Context: read CLAUDE.md and the balancer pseudocode in docs/playbook.md. sim/ already emits State.
Goal: sim/balancer.py implements the pseudocode: hot zones with hysteresis, cold zones, Thompson sampling per (action, context), targets split by spare capacity, 10% control group.
Constraints: hard rules 1-4 from CLAUDE.md are checked before any boost is sent; all randomness comes from the seed.
Done means: pytest covers every hard rule, including a warning zone on the path, and passes; on saturday with seed 42 the peak density of the hottest zone is lower with the balancer than without, and both numbers are printed.
Format: tests first, then the code.
Why: this is the core of the pitch; a juror will ask how we avoid sending everyone to the same place.
```

**Frontend (Dev B)**

```
Context: read CLAUDE.md and shared/contracts.md. I own web/. The server is not ready yet.
Goal: /ops shows the zone map (SVG polygons from the scenario) colored by load and tier, with a side panel for the metrics in State; first from shared/mock_state.json, then live from WS /ws/dashboard.
Constraints: Next.js + Tailwind, no map SDK; every tier has color + label + icon; edit only web/.
Done means: npm run dev opens /ops with no console errors; switching to the WebSocket takes one env variable; it stays readable on a 1280x720 projector.
Format: plan in 5 lines first, then build it step by step.
Why: the jury watches this screen for 4 minutes on a projector.
```

**Server si telefon (Dev D)**

```
Context: read CLAUDE.md and shared/contracts.md. I own server/ and the demo laptop.
Goal: a FastAPI app with every endpoint in contracts.md, WS /ws/dashboard at 2 Hz, WS /ws/attendee/{id}, and the static export of /p served from :8000.
Constraints: WebSockets only (no SSE, no polling); one process; LLM calls with a 2 s timeout and a template fallback.
Done means: after uvicorn server.main:app --port 8000 and cloudflared tunnel --url http://localhost:8000, a phone opens /p from the QR and receives a test boost; no errors in the server log.
Format: plan in 5 lines first.
Why: the jurors' phones must work on the first try.
```

**Safety (Dev C)**

```
Context: read CLAUDE.md and the "Senzori si safety" section of docs/playbook.md. I own vision/ and I want to understand every choice, because I will be asked about it.
Goal: vision/ reads a video file, estimates density per zone polygon (LWCC, homography from 4 ground points), computes crowd pressure with Farneback optical flow, assigns tiers (density 3/4/5 per m2 + robust z-score with median/MAD, 2-min hysteresis) and POSTs a SensorReading to /api/sensor every 2 s.
Constraints: OpenCV + lwcc on CPU; no face detection or identification; frames are never saved; edit only vision/.
Done means: on the test clip it sends valid SensorReadings every ~2 s; an injected density spike raises a warning within 30 s; pytest vision/ passes (z-score, hysteresis and CUSUM on synthetic series).
Format: plan first; for every method, one line on why this one and what the alternative was.
Why: the demo shows this alert live, and a wrong alert in front of the jury costs credibility.
```

### Pentru modulul de safety

La anomaly detection si anti-frauda cere agentului explicatia fiecarei alegeri (de ce median/MAD si nu medie/deviatie standard, de ce CUSUM, de ce histerezis) si noteaza alternativele: exact asta intreaba juratii tehnici.

## Kitul de la workshop: ce folosim

Kitul de la workshop-ul "Aveti un nou coleg in echipa" (3 skill-uri si deck-ul UniPulse) se potriveste cu planul nostru: il folosim ca sa lucram mai repede cu agentii si ca pitch-ul sa fie mai credibil, fara sa schimbam directia.

### Ce luam si cand

| Piesa | Ce facem cu ea | Cand |
| --- | --- | --- |
| skill project-log | `docs/LOG.md` pe hook: fiecare agent primeste deciziile echipei la fiecare prompt | sambata 10:00, o data |
| skill jury-review | review independent, cu subagent, pe `docs/CRITERIA.md` (mai jos); bucla de maxim 3 ture | 23:00 si 05:00 |
| skill hackathon-pitch | script, slide-uri, plan de demo cu backup, 10 intrebari; apoi repetitii cu juriu simulat | duminica 06:00, la freeze |
| prompt cu Done means | prompt-urile pe modul din sectiunea Brief au acum toate piesele | sambata 10:30 |
| handoff | cine preda modulul la tura de somn cere agentului un handoff si il salveaza in `docs/handoff-<modul>.md` | la fiecare schimb de tura |
| browser (Playwright MCP sau Claude in Chrome) | agentul testeaza `/p` ca un user si face capturi pentru slide-uri | dupa 18:00 |
| deck-ul UniPulse | structura si stilul slide-urilor, slide de validare cu cifre reale, QR la final | duminica dimineata |

### Ajustari ca sa mearga la noi

- skill-urile raman neschimbate (au fost testate de altii); le dam doar fisierele pe care le cauta: `docs/BRIEF.md` si `docs/CRITERIA.md`
- patru oameni pe branch-uri diferite scriu in acelasi `docs/LOG.md`, deci fiecare merge ar da conflict; il evitam cu un `.gitattributes` facut la 10:00:

```
docs/LOG.md merge=union
AI_USAGE.md merge=union
```

- `merge=union` pastreaza liniile din ambele parti in loc de conflict; ordinea intrarilor se poate amesteca, dar fiecare intrare are data si ora
- hook-ul din project-log ruleaza `tail`; pe Windows fara Git Bash sau WSL se foloseste `Get-Content -Tail 80`, cum spune si skill-ul
- cand nu stie formatul, hackathon-pitch presupune 3 min de pitch + 2 min de demo; al nostru (4 min in total + 3 min de intrebari) e scris in `docs/BRIEF.md`
- handoff-ul se salveaza pe modul, ca sa nu se suprascrie intre noi

### docs/CRITERIA.md

```
# Criterii de succes - MOVE, PLEASE! (Hackstage 2026)
Fiecare criteriu: TRECE sau PICA, cu dovada (comanda, output, fisier si linie, captura).

1. Pornire: proiectul porneste urmand doar pasii din README, pe un laptop pe care nu a mai rulat.
2. Harta live: /ops arata toate zonele scenariului saturday, colorate dupa incarcare, si se actualizeaza de cel putin 2 ori pe secunda.
3. Efect masurabil: cu seed 42, varful de densitate din cea mai aglomerata zona e mai mic cu sistemul pornit decat fara; ambele cifre apar pe ecran.
4. Telefon real: un iPhone si un Android intra din QR prin linkul tunelului, primesc un boost in cel mult 5 secunde de la declansare, il accepta, iar /ops se actualizeaza.
5. Reguli dure: testele pentru regulile 1-4 din CLAUDE.md trec (pytest), inclusiv cazul cu o zona in warning pe drum.
6. Safety: pe clipul de test, vision/ trimite citiri valide la /api/sensor la ~2 s, iar o crestere injectata de densitate produce o alerta warning in /ops.
7. Secrete: nicio cheie API, parola sau fisier .env in repo, nici in istoricul git.
8. Fara erori: demo-ul de 4 minute merge din butonul de scenariu de doua ori la rand, fara restart si fara erori in consola browserului sau a serverului.
9. Predare: README-ul listeaza librariile, componentele open-source, dataseturile, tool-urile AI si partile generate de AI.
```

Criteriile 2-6 tin de Functionalitate (25%, urmarita de juriu in timpul build-ului), 3 si 4 sustin si Impactul, iar 9 e cerinta de predare. Un criteriu nu se schimba ca sa treaca; daca pare gresit, decidem impreuna.

### docs/BRIEF.md (pentru skill-ul de pitch)

```
# Brief - MOVE, PLEASE! (Hackstage 2026)

## Intr-o fraza
MOVE, PLEASE! e un load balancer pentru oameni la festivaluri: vede unde se aglomereaza, prezice unde se umple in 15 minute si muta 5-10% din public cu recompense platite de sponsori, fara sa trimita pe nimeni spre o zona aglomerata.

## Format la juriu
- demo + pitch: 4 minute in total; apoi 3 minute de intrebari
- limba: romana
- vorbesc: [de completat sambata]
- criterii: Impact 30%, Functionalitate 25%, Originalitate 20%, Aplicabilitate 15%, Prezentare 10%; note de la 1 la 4; premiu doar peste 2,5 ponderat

## Juriul (roluri)
CEO-ul Beach, Please! si fondatorul NIBIRU; un web developer de la NIBIRU si Beach, Please!; Global Records (CEO, marketing, distributie si web); Bible Chat (CEO, CTO, CCO); un AI advisor de la Google; CEO-ul Genezio (monitorizare si incredere in AI); Vidra Productions; WBT; artisti si producatori.

## Date reale pe care avem voie sa le folosim
- cifre publice cu sursa, din docs/playbook.md (de ex. 155.000 de oameni intr-o zi la Beach, Please! 2026)
- rezultatele din simulare (seed 42), prezentate ca simulare
- sondajul de sambata: [n din 20], cu nota "intentie declarata, nu comportament masurat"
- nimic altceva; orice cifra neverificata = [de verificat]

## Reguli
- nume fictive pentru festival, artisti si sponsori, daca organizatorii nu au permis altfel
- continutul generat cu AI se marcheaza
- ce nu e gata se numeste "urmatorul pas" si nu se promite
```

### Validare rapida sambata (idee luata de la UniPulse)

UniPulse a aratat 20 de studenti consultati si 17 din 20, cu o nota mica: "ar folosi" inseamna intentie declarata dupa demo, nu utilizare masurata. Asa arata o cifra pe care juriul o crede.

- sambata intre 15:00 si 17:00, cel mai liber dintre noi intreaba 20 de participanti, fara nume, doua intrebari:
  1. "La ultimul festival mare ai renuntat la ceva (bar, mancare, toaleta, o scena) din cauza cozii sau a aglomeratiei?" da / nu
  2. "Daca aplicatia festivalului ti-ar arata ca la 3 minute de tine coada e mai mica si primesti o reducere acolo, ai merge?" da / poate / nu
- notam doar numaratorile, in `docs/LOG.md`
- pe slide: "n din 20", cu nota "intentie declarata, nu comportament masurat"; daca raspund mai putini, aratam cati au raspuns
- daca organizatorii permit, la cina facem si experimentul mic cu QR-ul

### Ce lasam deoparte

- MCP-uri pentru Notion si alte aplicatii: in 24 de ore nu ne trebuie, deciziile stau in `docs/LOG.md` si in playbook
- exemplele din workshop (site de hackathon, bot de Discord): au fost doar exercitii
- GitHub Copilot Student: dupa worksheet, verificarea poate dura cateva zile, deci nu mai prinde weekendul; cine nu are plan platit foloseste Codex CLI cu un cont ChatGPT
- aplicatia UniPulse in sine: e alt produs; luam doar forma deck-ului

### Siguranta skill-urilor

- le-am citit pe toate trei: sunt doar instructiuni, fara scripturi; singura comanda e hook-ul `tail -n 80 docs/LOG.md`, care doar citeste un fisier local
- pentru orice alt skill sau MCP: sursa cunoscuta, citim SKILL.md si fiecare script, nimic care cere chei sau trimite date in afara
- un skill sau un MCP ruleaza cu drepturile noastre si poate aduce prompt injection: e acelasi risc de supply chain ca la pachetele din npm sau pip

## Surse

Toate sursele din playbook, pe categorii; in sectiuni, fiecare cifra are linkul langa ea.

### Hackathon

- Hackstage: [site](https://hackstage.ai/) si [regulament](https://hackstage.ai/rules)

### Beach, Please! si NIBIRU

- recordul de 155.000 intr-o zi: [Zile si Nopti](https://zilesinopti.ro/?p=867524); bilantul editiei 2026: [Zile si Nopti](https://zilesinopti.ro/?p=867737)
- deschiderea NIBIRU si suprafata: [Revista Biz](https://www.revistabiz.ro/se-deschide-beach-please-iar-apoi-se-deschide-si-nibiru-cea-mai-noua-statiune-de-pe-litoral/); 1.000.000 de vizite: [Zile si Nopti](https://zilesinopti.ro/2026/08/10/nibiru-depaseste-pragul-1000000-vizite/)
- reguli de acces: [Gandul](https://www.gandul.ro/actualitate/ce-este-strict-interzis-sa-aduci-in-incinta-festivalului-beach-please-regulamentul-oficial-de-acces-20942298); cashless doar cu bratara: [Beach, Please!](https://account.beach-please.ro/)
- poarta eMAG Genius: [StartupCafe](https://startupcafe.ro/selly-emag-proiecte-nibiru-beach-please-beneficii-abonati-genius-99563)
- aplicatii: [Beach, Please!](https://apps.apple.com/mx/app/beach-please/id6517347898), [Untold](https://apps.apple.com/nl/app/untold/id1019269879?l=en-GB)
- conectivitate Orange: [Revista Biz](https://www.revistabiz.ro/cea-mai-rapida-retea-din-romania-si-a-demonstrat-din-nou-performanta-la-cele-mai-mari-evenimente-ale-verii/); cazuri medicale in ziua 3: [Orange / ZF](https://www.orange.ro/info/news/zf/article/bilantul-dupa-treia-zi-beach-please-359/2988732); intoarcerea cu trenul: [Stirile ProTV](https://stirileprotv.ro/stiri-despre/please/)

### Siguranta multimilor si capacitati

- praguri de densitate si iesiri: [Stockton Council](https://stockton.gov.uk/2i-crowd-dynamics)
- crowd pressure si Hajj 2006: [Helbing et al.](https://arxiv.org/pdf/1309.1609), [Helbing, Johansson, Al-Abideen 2007](https://arxiv.org/pdf/physics/0701203)
- viteza in functie de densitate: [Seyfried et al. 2005](https://web3.arxiv.org/pdf/physics/0506170), [Seyfried et al. 2007](https://arxiv.org/pdf/physics/0702004v1)
- toalete: [Purple Guide, prin Pembrokeshire](https://www.pembrokeshire.gov.uk/faq-planning-your-event/how-many-toilets-do-i-need-to-provide-for-my-outdoor-event), [Ticket Fairy](https://www.ticketfairy.com/blog/toilets-showers-and-greywater-at-volume-festival-sanitation-at-scale.md)
- baruri si vendori: [Tickts](https://tickts.co.uk/blog/how-to-set-up-manage-event-bar), [Ticket Fairy](https://www.ticketfairy.com/blog/vendor-slas-speed-hygiene-and-smiles-at-country-music-festivals.md)

### Sisteme existente si cercetare

- [Crowd Connected](https://www.crowdconnected.com/downloads/Crowd-Connected-Return-to-Live-2021.pdf), [Outsight + Telenet, Tomorrowland](https://www.outsight.ai/insights/outsight-selected-for-entertainmentlabs-crowd-monitoring-challenge/), [PwC Crowd Management Platform](https://www.pwc.de/en/public-sector/ai-and-mobile-solutions/pwc-crowd-management-platform.html), [TU Delft, SAIL 2015](https://trid.trb.org/View/1495632)
- Seul dupa Itaewon: [numarare AI](https://biz.heraldcorp.com/article/10900052), [panouri LED](https://www.asiae.co.kr/en/article/2023102407133410000)
- [Hajj, Haase et al.](https://pubsonline.informs.org/doi/pdf/10.1287/opre.2018.1798), [Drishti 2026](https://arxiv.org/pdf/2606.05185), [INSINC, Stanford](https://dcmpx.remotevs.com/edu/stanford/web/PL/~balaji/papers/13INSINC.pdf), [Krall et al.](https://arxiv.org/pdf/2105.11790)
- Wi-Fi si MAC randomizat: [brevet USPTO](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12604258); retele mobile saturate: [The Guardian, prin PressReader](https://www.pressreader.com/usa/the-guardian-usa/20230826/282218015348150)
- push si oferte: [ISR 2024](https://pubsonline.informs.org/doi/abs/10.1287/isre.2021.0206), [Airship, US Open](https://airship.com/customers/us-open); cozi virtuale: [Ticket Fairy](https://www.ticketfairy.com/blog/virtual-queues-smart-line-management-in-2026-tech-solutions-to-eliminate-waiting-at-events); bratari RFID: [Intellitix](https://www.intellitix.com/blog/rfid-pt2)

### CV, tooling si legal

- [LWCC](https://pypi.org/project/lwcc/), [CSRNet](https://github.com/leeyeehoo/CSRNet-pytorch), [DM-Count](https://github.com/cvlab-stonybrook/DM-Count), [JuPedSim](https://pypi.org/project/jupedsim), [Ultralytics](https://www.ultralytics.com/license), [RF-DETR](https://roboflow.com/model-licenses/rf-detr)
- [Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/), [vibratia pe iOS](https://caniuse.com/mdn-api_navigator_vibrate), [wake lock](https://caniuse.com/wake-lock)
- [EDPB 3/2019](https://www.edpb.europa.eu/sites/default/files/files/file1/edpb_guidelines_201903_video_devices_en.pdf), [AI Act art. 5](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5)

## Anexa: plan B si ce urmeaza dupa

Ideile de rezerva, daca organizatorii ne muta pe alta provocare, si ce facem cu proiectul dupa hackathon.

### Plan B: SOUNDCHECK (provocarea Jackpot)

Motor de continut UGC generat cu AI pentru artisti, in patru pasi: CREATE (variante de clipuri si slideshow-uri), TEST (postari de proba pe audiente mici), SCALE (mai mult buget pe ce merge), PROTECT (detectia fraudei cu boti in campaniile de clipping). Echipa l-a respins ca idee principala; ramane doar rezerva.

Ce gasisem in prima zi (de reverificat daca il folosim):

- TikTok Content Posting API neauditat: doar postari private si maxim 5 utilizatori pe 24 h; Instagram are Trial Reels prin API
- AI Act art. 50 cere marcarea continutului generat cu AI
- piata de clipping plateste in jur de $1 la 1.000 de vizualizari, iar frauda cu boti e principala problema: acolo intra anomaly detection
- Sora (app si API) a fost oprit in 2026, deci generarea video trece pe alte modele

### Alte idei din brainstorming

- Breakout Radar: detectia artistilor in crestere din semnale de streaming si social (anomaly detection pe curbe de crestere)
- Concert la clipuri: taierea automata a inregistrarilor de concert in clipuri scurte
- Brand Match: potrivirea artistilor cu branduri
- Fan Missions: misiuni gamificate pentru fani

### Dupa hackathon

- daca iese bine: propunere de pilot pe sezonul NIBIRU 2027, pornind de la datele care exista deja (bratari, cashless, camere, app, Wi-Fi Orange)
- fiecare isi poate pune modulul in portofoliu (GitHub, CV); safety-ul, de exemplu, e un proiect complet de anomaly detection in timp real (z-score robust, CUSUM, histerezis, Isolation Forest pe frauda)
- lectiile din demo (ce a mers, ce a picat) se noteaza duminica seara, cat sunt proaspete
