# Jurnal - MOVE, PLEASE! (Hackstage 2026)

Memoria proiectului. Hook-ul pune ultimele 80 de linii in contextul fiecarui agent, la fiecare prompt.
Format: Done / Decided / Didn't work / Next. Nu stergem intrari vechi; o decizie schimbata = intrare noua.
Fara parole, chei API sau date personale aici.

## Sambata 10:35
Done: setup repo (CLAUDE.md, START.md, docs/BRIEF.md, docs/CRITERIA.md, docs/playbook.md, shared/contracts.md); jurnal docs/LOG.md + hook UserPromptSubmit in .claude/settings.json + sectiunea "Log" in CLAUDE.md
Decided: hook-ul foloseste `tail` (merge cu Git Bash pe Windows, macOS, Linux), ca sa mearga la toata echipa prin git; docs/LOG.md are merge=union in .gitattributes ca sa nu dea conflicte
Next: skill-urile in .claude/skills/, test hook, commit + push, apoi branch-urile dev-a..dev-d
