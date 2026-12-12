---
name: project-log
description: Sets up and maintains the project log (docs/LOG.md, injected automatically by a hook, with rules in CLAUDE.md), writes handoffs for new sessions and progress summaries. Use it when a project starts ("let's start the project", "setup"), after every finished task, and when someone asks for a handoff, a new session, "what have we done so far", "where did we leave off" or a summary for the team, in any language (for example "pornim proiectul", "unde am rămas").
---

# Project log

Goal: no agent and no teammate ever loses a decision again. The log is the project's memory, and the hook puts it into context automatically on every prompt.

## Setup (once, if `docs/LOG.md` does not exist)

1. Create `docs/LOG.md` with the project name and a first entry (format below).
2. Add this section to `CLAUDE.md` (create the file if it is missing):

   ```markdown
   ## Log
   - Before any answer, read docs/LOG.md.
   - After every finished task, add an entry to docs/LOG.md.
   - Never delete old entries; correct them by adding a new entry.
   ```

3. Add the hook to `.claude/settings.json`. If the file exists, **merge** with what is there, never overwrite:

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         {
           "hooks": [
             {
               "type": "command",
               "command": "tail -n 80 \"$CLAUDE_PROJECT_DIR\"/docs/LOG.md 2>/dev/null || true"
             }
           ]
         }
       ]
     }
   }
   ```

   On Windows without Git Bash or WSL, adapt the command for PowerShell (for example `Get-Content -Tail 80`).

4. Test it: show the user that the log content shows up in context on the next prompt. If it doesn't, tell them to restart the Claude Code session.

## After every finished task

Append an entry at the end of `docs/LOG.md`:

```markdown
## [day] [time]
Done: [what changed, concretely, with the main files]
Decided: [the decision and the reason, in one sentence]
Didn't work: [what was tried and failed, so nobody repeats it]
Next: [the next step]
```

Keep lines short. Skip empty fields. If the log grows past roughly 300 lines, suggest summarizing the old entries in a `## Summary until [date]` section, keeping every decision.

## Handoff for a new session

When the user asks for a handoff, or the session has become long and confused, write a ready-to-paste prompt with:

1. The project goal in one sentence.
2. What is done and works.
3. The important decisions and why.
4. What didn't work.
5. The key files, with paths.
6. The next 3 steps, in order.

Also save it in `docs/HANDOFF.md`, then tell the user to open a new session (or run `/clear`) and paste it.

## Summary for the team or the pitch

When someone asks "what have we done" or "where are we", answer from the log, not from memory: progress by day, the big decisions, what is left. No implementation detail unless asked.

## Rules

- Write the log in the team's language.
- Never put passwords, API keys or personal data in the log.
- Don't rewrite history: a changed decision gets a new entry that says what changed and why.
