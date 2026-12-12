---
name: hackathon-pitch
description: Prepares the team's hackathon pitch from the project files (timed script, slide outline, demo plan with a backup, likely jury questions) and runs rehearsals with a simulated jury. Use it when the team asks for a pitch, a jury presentation, a demo plan, "how do we present", "what do we say at the end" or a rehearsal before judging, in any language (for example "fă-mi pitch-ul", "cum prezentăm").
---

# Hackathon pitch

Goal: a short, truthful, memorable pitch built only from what actually exists in the project. Juries score what they see, not what you promise.

## Step 1. Gather the material

Read, if they exist: `README.md`, `docs/LOG.md`, `docs/BRIEF.md`, `docs/PLAN.md` and the project structure. Run the app if you can, so you know what really works.

Then ask the team, in a single message, only what is missing:

1. How many minutes for the pitch and how many for the demo? (if they don't know: 3 minutes pitch, 2 minutes demo)
2. What are the judging criteria? (if they don't know: impact, innovation, technical execution, presentation)
3. Who speaks, and in what order?
4. Is there any real data (a survey, users who tested it, numbers)? Never invent any.

## Step 2. Find the story

Write it in 6 sentences, before anything else:

1. **The problem:** who has it, how often, what it costs them. Concrete, with a real person or a situation from their life.
2. **The solution in one sentence:** "X helps Y do Z without W."
3. **The "wow" moment of the demo:** the one thing the jury must remember.
4. **How it works:** the technology in one sentence, for the technical judges.
5. **Why it matters:** impact or business model, with numbers only if they are real.
6. **The ask / what's next:** one concrete next step.

Show the team these 6 sentences and get their confirmation before you continue.

## Step 3. Write the deliverables

Save everything in `docs/pitch/`:

- **`script.md`**: the script per speaker, with timestamps (`0:00 Ana: ...`). Pace: about 130 words per minute (a little faster in English, a little slower in Romanian). Short sentences, no undefined jargon.
- **`slides.md`**: the slide outline, one idea per slide, at most 1 slide per 30 to 40 seconds. For each one: the title, what is on screen (image, number, screenshot) and what is said.
- **`demo.md`**: the exact demo steps, the data prepared in advance, and a **backup plan** (recorded video or screenshots) in case the live demo fails.
- **`questions.md`**: 10 likely jury questions, each answered in at most 2 sentences. Always include: "How is this different from [the obvious competitor]?", "What did you actually build this weekend?", "Who pays for it?", "What didn't work?".

## Step 4. Check before handing over

- [ ] The duration, computed from the word count, fits the time limit with a 10% buffer.
- [ ] Every feature mentioned exists in the project. Anything unfinished is called "in progress" or "next step".
- [ ] No invented numbers. Anything unverified is marked `[to verify]`.
- [ ] A table shows which part of the pitch covers each judging criterion.
- [ ] The first 15 seconds state the problem, not the team name.

## Rehearsal mode

When the team says "rehearsal", "simulate the jury" or pastes a rehearsal transcript:

1. Play a demanding but fair hackathon jury.
2. Say how long it took compared with the limit.
3. Ask 3 hard questions, one at a time, and wait for each answer.
4. Score each criterion from 1 to 10, with one concrete thing to improve for each.

## Rules

- Never promise features that don't exist. Juries ask, and a false promise costs more than a missing feature.
- Never invent data, quotes or users.
- Write the pitch in the language the team will present in. Talk to the team in the language they write to you in.
