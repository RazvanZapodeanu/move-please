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
