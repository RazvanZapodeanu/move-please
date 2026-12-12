# Contracte de date (JSON)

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
  "t": 8460, "clock": "20:21", "seed": 42, "speed": 60,
  "zones": [
    {"id": "stage_main", "count": 41200, "density": 1.37, "load": 0.69, "wait_s": 0,
     "tier": "normal", "trend": 0.004, "pressure": 0.003}
  ],
  "boosts": [],
  "alerts": [],
  "metrics": {"peak_density": 3.1, "minutes_over_4": 0, "avg_wait_bar_s": 240,
              "exit_rate_ppm": 0, "moved_total": 5200, "reward_cost_lei": 8400,
              "sponsor_visits": 3100, "accept_rate": 0.12, "peak_density_without": 3.8}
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
  "starts_t": 8460, "expires_t": 9360, "targets": 340, "max_claims": 300, "accepted": 0, "claimed": 0,
  "status": "active", "reason": "bar_main_1 la 92%, bar_east_2 la 38%, 3 min de mers"
}
```

`targets` = cui i s-a trimis oferta, `accepted` = cati au acceptat, `claimed` = cati au revendicat la zona tinta (vizite verificate); oameni simulati si telefoane reale, adunati.

`type`: info, flash, partner, raffle, order\_route, arrival\_slot, exit\_slot, ops.

### 5. Eveniment de participant (telefon catre backend, `POST /api/event`)

```json
{"attendee_id": "a_7f3c", "type": "accept", "boost_id": "b_0142", "zone_id": "bar_main_1",
 "ts": 8471, "age_band": "18+"}
```

`type`: join, accept, decline, claim, checkin, leave. `attendee_id` e anonim, generat pe telefon. `age_band`: "<16", "16-17", "18+".

Join (telefon catre backend, `POST /api/join`, din QR):

```json
{"attendee_id": "a_7f3c", "age_band": "18+", "opt_in": true, "zone_id": null}
```

`opt_in`: `true` doar dupa un „Da” explicit pe pagina; daca lipseste, e `false` si telefonul nu primeste oferte (regula 3). `zone_id` vine din QR, daca QR-ul numeste o zona, altfel `null`. Un join repetat cu acelasi id (reload) pastreaza `age_band` de la primul join (regula 4); `opt_in` se poate schimba oricand.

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
| POST | /api/join | participant nou, din QR (corpul e la #5, cu `opt_in`) |
| POST | /api/event | accept, decline, claim, checkin |
| POST | /api/sensor | citire de la CV sau alta sursa |
| POST | /api/control | play, pauza, viteza, scenariu, balancer pornit sau oprit |
| POST | /api/ack/{alert\_id} | omul confirma o alerta |

### Schimbari dupa 10:30

- Sambata 12:55 (Dev C/Dev D, aprobat de Razvan): `accepted` pe Boost (#4), ca un accept sa se vada pe `/ops` (criteriul 4); `opt_in` in corpul lui `POST /api/join` (#5), ca ofertele sa plece doar la cine a spus „Da” (regula 3). Formatul mesajelor de pe `/ws/attendee/{id}` si al lui `POST /api/control` e in `server/README.md`.
- Sambata 18:05 (Dev C, integrator, cerut de Razvan): `metrics.peak_density_without` (#2) este `peak_density` din aceeasi seara fara balancer (acelasi seed, acelasi `t`), pentru comparatia with/without de pe `/ops`. Mock-ul nu are o seara fara balancer si trimite `null`. Pentru claritate: `peak_density` este cea mai mare densitate medie de zona (oamenii din zona / `area_m2`) vazuta pana la `t`, in oricare zona. Nu e densitatea locala dintr-un punct. `reward_cost_lei` este suma claim-uri × `reward.value_lei` a boost-urilor.
- Sambata 18:12 (Dev C, integrator, cerut de Razvan): `clock` (#2) porneste la 18:00 cand `t = 0`, ca in simulare (`sim/run.py`); inainte era 20:00. Exemplul de mai sus: `t` = 8460 → „20:21”.
- Sambata 21:50 (Dev C, integrator, cerut de Razvan): fiecare zona din State (#2) are `load_15m`, incarcarea prognozata peste 15 minute (`sim/forecast.py`: EWMA cu alpha 0,3 pe pas plus tendinta, metoda Holt; niciodata sub 0). `trend` nu mai e 0 in simulare: e tendinta netezita a incarcarii, pe minut (ca in mock). Balancer-ul din `sim/run.py` porneste pe `max(load, load_15m)` > 0,85. `/ops` arata „in 15 min: X%”. Campul e optional pentru cine citeste (`load_15m?` in `web/src/lib/mock.ts`).
- Duminica 00:30 (Dev C, integrator, cerut de Razvan): `shared/scenarios/saturday.json` are acum un program pentru toata seara (18:00-03:00): 15 valuri `transfer_surge` si un eveniment nou, `wander` (`agents_per_step` agenti alesi aleator se muta la fiecare pas intr-o zona aleasa dupa `capacity_plan`; implementat in `sim/run.py`, `Evening._events`). Seed 42 neschimbat. Cifrele serii se schimba: varf 3,46 fara balancer / 2,97 cu (inainte 2,71 / 2,25). Testele lui Dev A (`tests/`) trec neschimbate.
- Duminica 00:35 (Dev C, integrator, cerut de Razvan): balancer-ul din `sim/run.py` porneste din nou pe incarcarea de acum (`load` > 0,85, se opreste sub 0,75), nu pe `max(load, load_15m)` (schimbarea de la 21:50). `load_15m` ramane in State, doar pentru afisare pe `/ops`. Cifrele serii devin: varf 3,46 fara balancer / 2,88 cu (in locul lui 2,97 de la 00:30).
- Duminica 01:14 (Dev C, integrator, cerut de Razvan): endpoint nou `GET /api/control`: `{"local": true, "actions": ["reset", "test_boost"]}` de pe laptopul cu serverul, `{"local": false, "actions": []}` prin tunel (dupa antetele Cloudflare). `/ops` arata butoanele de scenariu (Reset, Trimite oferta de test) doar cand e `local: true`; `POST /api/control` ramane 403 prin tunel.
