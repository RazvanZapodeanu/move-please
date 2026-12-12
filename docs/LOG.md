# Jurnal - MOVE, PLEASE! (Hackstage 2026)

Memoria proiectului. Hook-ul pune ultimele 80 de linii in contextul fiecarui agent, la fiecare prompt.
Format: Done / Decided / Didn't work / Next. Nu stergem intrari vechi; o decizie schimbata = intrare noua.
Fara parole, chei API sau date personale aici.

## Sambata 10:35
Done: setup repo (CLAUDE.md, START.md, docs/BRIEF.md, docs/CRITERIA.md, docs/playbook.md, shared/contracts.md); jurnal docs/LOG.md + hook UserPromptSubmit in .claude/settings.json + sectiunea "Log" in CLAUDE.md
Decided: hook-ul foloseste `tail` (merge cu Git Bash pe Windows, macOS, Linux), ca sa mearga la toata echipa prin git; docs/LOG.md are merge=union in .gitattributes ca sa nu dea conflicte
Next: skill-urile in .claude/skills/, test hook, commit + push, apoi branch-urile dev-a..dev-d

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
