# Corvane Flight Finishing

A weekly production planner for January 11–15, 2027. Review inbox changes, adjust machine availability, and schedule 22 orders across eight production lines. No API key is required.

## Run locally

Install Python 3.11 and Node.js 22 or newer. Open two terminals at the repository root.

**Terminal 1 — Backend**

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend**

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000` in your browser. Try approving the quantity change for order #4116. Total demand should increase from 2,549 to 2,584 parts. Select **Generate schedule**, then click a timeline block to follow the order through prep, coating, and inspection.

## Plan history

Each time you generate a schedule, the planner saves a version locally. Use **Plan history** to view past schedules and **Compare with** to see what changed.

- **Restore** replaces your current inputs and inbox decisions with those from a saved version.
- **Tessa Moreno → Reset local plan** clears your edits and inbox decisions. Saved versions remain available.

## How it works

- Next.js, TypeScript, and Tailwind CSS power the review screens and machine timeline.
- FastAPI and Pydantic validate edits. SQLite stores changes separately from the read-only factory data.
- Google OR-Tools CP-SAT assigns machines and times. A separate validator checks each schedule and calculates the metrics before display.

Inbox suggestions were manually curated from the 48 exported messages. The demo includes no live AI extraction. Only approved changes affect the schedule.

## Scheduling priorities

Orders marked **Must meet deadline** must finish on time. The solver then optimizes these goals in order, breaking ties at each step.

1. Maximize orders ready on time.
2. Maximize parts inspected by Friday.
3. Maximize Rush orders ready on time.
4. Minimize total tardiness.
5. Minimize overtime.

## Key assumptions

- An order is ready to ship when final inspection ends. All open orders count toward the on-time rate, including unscheduled orders.
- Each order runs as one batch. The planner assumes sufficient material after arrival and enough drying space.
- Replanning covers the full week.

## Run checks

From the repository root, run the backend tests and frontend checks.

```sh
.venv/bin/python -m pytest -q
cd frontend
npm run build
npm run typecheck
```
