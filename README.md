# MOVE, PLEASE!

Load balancer de multime, in timp real, pentru festivaluri (Hackstage 2026). Cand o zona se umple, sistemul trimite oferte optionale (o recompensa intr-o zona mai libera) unei parti mici din public, direct pe telefon, dintr-un QR, fara aplicatie. Siguranta are prioritate: o camera masoara densitatea, iar nicio oferta nu trimite oameni spre o zona aglomerata.

**Demo live:** https://mike-drag-allowed-promoted.trycloudflare.com/ops/ (telefoanele: aceeasi adresa, cu `/p/` la final). Linkul e temporar si merge doar cat ruleaza laptopul cu serverul.

## Ce merge acum

- **Simularea, fara si cu balancer.** O seara de festival fictiva (6 zone, 155.000 de oameni, seed 42) ruleaza de doua ori. Pe `/ops`, varful de densitate e **2,71 oameni/m² fara balancer** si **2,24 cu balancer (−17%)**, exact cifrele pe care le da `python -m sim.run`. Metrica e cea mai mare densitate medie de zona (oameni / suprafata zonei) atinsa pana in acel moment. Tot acolo: **20.535 de vizite (simulate)** si **102.675 lei** cost al recompenselor (5 lei pe vizita). Harta se actualizeaza de 2 ori pe secunda.
- **Oferte pe telefon, din QR.** Pagina `/p` cere grupa de varsta si un „Da” explicit, apoi primeste ofertele pe WebSocket (sunet, flash, ecran aprins). Acceptul si confirmarea vizitei trec prin anti-frauda: drumul pe jos (pentru `too_fast` si `impossible_travel`), duplicate, rafale, intrari-iesiri repetate (farming) si, optional, Isolation Forest. Codul de confirmare se roteste la 30 s.
- **Reguli de siguranta, verificate de server la fiecare oferta:**
  - nimeni nu e trimis spre sau printr-o zona in warning (circuit breaker);
  - un boost atinge cel mult 20% din oamenii unei zone;
  - maxim 3 oferte pe seara, la cel putin 30 de minute distanta, doar cu opt-in;
  - nimic cu alcool sub 18 ani si nicio oferta tintita sub 16 ani;
  - texte publice neutre.

  Tier-urile (normal, advisory, warning, critical) vin din pragurile 3 / 4 / 5 pers/m², plus abatere robusta (mediana/MAD), CUSUM, presiune si histerezis. Prin tunel, comenzile de operator (reset, senzori, confirmarea alertelor) sunt blocate (403).
- **Camera calibrata pe o numaratoare manuala.** Densitatea vine din video, cu DM-Count pre-antrenat: suma hartii de densitate pe zona, impartita la aria reala (omografie). Pe clipul de test, modelul numara cu ~25% sub o numaratoare de mana (124 de capete), asa ca am pus un factor de 1,34. Un val de densitate injectat da warning in 8-12 s (8 s cu modelul pe video, ~12 s pe server, din replay), apare ca alerta pe `/ops` si opreste ofertele spre zona camerei. Detalii in [vision/README.md](vision/README.md#cv-pe-video).

## Ce e simulat si ce e real

| Simulat | Real |
|---|---|
| multimea: 31.000 de agenti × 5 oameni, scenariul fictiv `shared/scenarios/saturday.json`, viteza 60× (un minut simulat pe secunda) | telefoanele: browser real, din QR, prin tunel; ofertele, acceptul si confirmarea trec prin server si anti-frauda |
| cine accepta ofertele in simulare (45%, cu seed), vizitele si costul de pe `/ops` | regulile de siguranta, aplicate pe server pentru fiecare oferta |
| sponsorii, festivalul si recompensele (toate fictive) | numaratoarea din video pe un clip real (Pexels); in demo, citirile inregistrate din el sunt redate catre server si schimba tier-ul zonei East Stage |

**Limite cunoscute:**
- **Tier-ul camerei** blocheaza ofertele, dar nu schimba multimea simulata, pentru ca seara e calculata dinainte.
- **Seara se misca** doar in primele ~76 s; apoi reia singura de la 18:00 (bucla de demo).
- **Mod demo** (implicit): fiecare telefon primeste oferte de test automate (prima la ~15 s, apoi la ~60 s), cu aceleasi reguli.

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

## Unelte AI

- **Claude Code (Claude Opus 5.5).** A scris codul si testele din `vision/` si `server/`, integrarea si, la cererea lui Dev C, partile din `web/` care vorbesc cu serverul.
- **OpenAI Codex.** A asistat la `sim/`, `tests/` si `web/`; detaliile sunt in [AI_USAGE.md](AI_USAGE.md).
- **Ce s-a decis si de ce:** in `docs/LOG.md`.
- **Librariile, licentele, modelele pre-antrenate, datele si uneltele AI pentru `vision/`:** sectiunea [Pentru predare (criteriul 9)](vision/README.md#pentru-predare-criteriul-9-ce-foloseste-vision) din `vision/README.md`.
- **La rulare nu se apeleaza niciun LLM:** textele catre public si alertele sunt template-uri fixe.
