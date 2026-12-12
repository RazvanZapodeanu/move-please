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

## Log
- Before any answer, read docs/LOG.md.
- After every finished task, add an entry to docs/LOG.md.
- Never delete old entries; correct them by adding a new entry.
