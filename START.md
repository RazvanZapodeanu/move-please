# Start sambata

Kitul e doar documentatie, fara cod: regulamentul permite ideea, schitele si cercetarea facute inainte. Codul il scriem toti de la 10:00.

## 10:00 - Dev D, pe laptopul de demo

1. Creeaza repo-ul (privat) si da acces celorlalti trei.
2. Copiaza in radacina repo-ului tot continutul acestui folder, inclusiv fisierele cu punct (`.gitattributes`, `.gitignore`).
3. Pune cele 3 skill-uri de la workshop in `.claude/skills/`: `project-log/SKILL.md`, `jury-review/SKILL.md`, `hackathon-pitch/SKILL.md`.
4. Porneste Claude Code in repo si scrie: "Foloseste skill-ul project-log si configureaza jurnalul proiectului." Verifica sa mearga hook-ul.
5. Commit si push; ceilalti fac clone.

## 10:15 - toti

1. Fiecare isi face branch-ul: `dev-a`, `dev-b`, `dev-c`, `dev-d`.
2. Porneste Claude Code din radacina repo-ului; `CLAUDE.md` se citeste singur.
3. Apasa Shift+Tab (plan mode) si lipeste promptul tau din `docs/playbook.md`, sectiunea "Primul prompt pe modul".
4. Citeste planul, aproba-l, abia apoi lasa agentul sa scrie cod.

## Ce citeste fiecare (10 minute, din playbook)

- toti: TL;DR, Echipa si cele 24 de ore, Riscuri (partea "La hackathon si in demo")
- Dev A: Contracte, Simularea, Balancer
- Dev B: Arhitectura, Contracte, Demo si pitch
- Dev C: Contracte, Senzori si safety
- Dev D: Arhitectura, Brief pentru agentii AI, Kitul de la workshop, Demo si pitch, Hackstage: reguli

## Reguli scurte

- fiecare lucreaza doar in folderul lui; orice schimbare in `shared/` se anunta
- o sesiune de agent pe subiect; `/clear` cand schimbi subiectul
- integrari la 14:00, 18:00 si 23:00 (Dev D)
- cheile API stau doar in `.env` (deja in `.gitignore`), niciodata in chat sau in repo
