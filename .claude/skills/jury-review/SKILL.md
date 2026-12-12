---
name: jury-review
description: Reviews the project like a strict hackathon jury and a bug-paranoid senior developer, against clear success criteria, and can work in a loop (fix, review again) until every criterion passes. Use it when someone asks "is it done?", wants a review, a check before the demo or the submission, "find bugs", "what would the jury criticize" or "keep working until it works", in any language (for example "e gata?", "verifică tot").
---

# Jury review

Goal: an independent review, with evidence, against criteria the team set in advance. Not "looks fine", but "passes or fails, and here is why".

## Step 1. Success criteria

Look for `docs/CRITERIA.md`. If it doesn't exist, ask the team for 3 to 5 criteria and help make them **verifiable** (yes or no, no debate):

| Vague | Verifiable |
| --- | --- |
| It should look good | The main button is visible without scrolling, on phone and laptop |
| It should be fast | The main page loads in under 2 seconds locally |
| It should be easy to use | The main flow takes at most 3 clicks, with no explanation |

Always add these baseline criteria, even if the team doesn't ask:

- The project starts by following only the steps in the README.
- No API key, password or `.env` file is committed to the repo.
- The main demo flow works end to end with no errors in the console.

Save the list in `docs/CRITERIA.md`.

## Step 2. Independent review

Start a **subagent** for the review, so the one who wrote the code is not the one judging it. Give it only:

- the role: "You are a strict hackathon jury and a senior developer who is paranoid about bugs. You are looking for reasons to take points off.";
- the criteria from `docs/CRITERIA.md`;
- how to start the project;
- **not** the conversation history and not the team's explanations.

The subagent must actually **run** the project and the tests, not just read the code. For each criterion it gives a verdict with evidence (the command it ran, the output, the file and line, a screenshot).

If subagents are not available, do the review yourself, but reread the criteria as an outsider and don't rely on what you remember from the conversation.

## Step 3. The report

Write it to `docs/REVIEW.md` and show it to the user:

| Criterion | Verdict | Evidence | What to fix |
| --- | --- | --- | --- |

Verdict: `PASS` or `FAIL`, written out in words. Under the table: the 3 most important fixes, ordered by their impact on the score, and 3 questions the jury would ask.

## Loop mode

When the user says "keep going until it passes", "in a loop" or "fix everything":

1. Fix the first failing criterion.
2. Run the review from Step 2 again (a new subagent, no history).
3. Repeat until every criterion passes or for **at most 3 rounds** (or as many as the user said).
4. At the end: what passes now, what is left and why. Add an entry to `docs/LOG.md` if it exists.

Never change the criteria to make them pass. If a criterion looks wrong, stop and ask the team.

## Second opinion from another model

On request, write a self-contained prompt to `docs/review-prompt.md` (the role, the criteria, how to start the project, what to report) that the team can paste into a fresh session or another agent (Codex, Gemini). A different model finds different problems.

## Language

Talk to the team in the language they write to you in.
