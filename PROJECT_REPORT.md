# FlowPilot project report

AI Automation Engineering, project 01. Date: 2026-12-03.

## Architecture
```
React SPA (frontend/) ──HTTP + Bearer JWT──> FastAPI (app/api) ──> services ──> PostgreSQL
                                                                      └─> Redis ──> Celery ──> LangGraph engine
                                                          adapters: LLM (mock | Anthropic), safe HTTP, notifications
```
Modular monolith backend. The frontend uses only existing endpoints; Phase 2 changed no backend code
(only documentation and `.dockerignore`, which now excludes `frontend/` from the backend image).

## Features
* **Dashboard:** workflow totals, active/inactive, recent runs, success/failure figures, AI calls,
  latency, tokens and estimated cost when reported.
* **Builder:** drag-and-drop canvas, all 11 node types with forms generated from `/node-types`,
  condition rules, triggers, retries, local and server validation, save, duplicate, activate,
  deactivate, webhook secret rotation.
* **Templates:** the three sample workflows, read from `app/samples/`.
* **Execution monitoring:** filtered history, graph of the executed version with step states, step
  input/output, errors, logs, AI calls, notifications, cancel, "run again".
* **Approval inbox:** pending and history, role-aware approve/reject with comment, status follow-up.
* **Settings:** mock/real provider (read-only), triggers and webhook URLs, encrypted secrets (admin).

## Technologies
Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Redis, Celery, LangGraph, Docker Compose,
Pytest · React, TypeScript, Vite, Tailwind CSS, React Flow, Node test runner.

## Verification results
Environment: cloud sandbox, Node 22, Python 3; package installation was blocked.

| Check | Result |
|---|---|
| Backend `pytest` (unchanged code) | **111 passed, 3 skipped** (the skipped items include the whole FastAPI test file, the LangGraph test and the PostgreSQL test) |
| Frontend `node --test` (logic, API client, server-rendered components) | **16 passed, 0 failed** (run with the sandbox's global React 19 and tsx) |
| TypeScript, framework and logic modules and all UI sources | no errors other than implicit-`any` event parameters, which come from the minimal stand-in React/React Flow type stubs. **Not a real type check of the UI** |
| esbuild bundle and Tailwind 4.3 CSS compile | succeeded (React Flow replaced by a stand-in) |
| Browser run (Playwright, Chromium) | **17 of 17 checks passed**, no console errors; see limits below |
| `npm install`, `npm run build` (Vite), real `tsc` with `@types/react` | **NOT RUN** |
| React Flow canvas: rendering, drag, drop, connecting, deleting | **NOT RUN** |
| Real FastAPI, PostgreSQL, Alembic, Redis, Celery, LangGraph, Docker | **NOT RUN** |
| Real Anthropic API | **NOT RUN** |

### What the browser run did and did not prove
It ran the real frontend (except the canvas) against the real Phase 1 route modules, services, engine
and mock AI provider, with an in-memory store and inline execution. FastAPI itself was replaced by a
small throwaway adapter over Starlette, and React Flow by a list of nodes. Covered: login and failed
login, templates, validate/activate, invoice run to approval, approve and reject, the other samples,
building and editing workflows (steps added by click, connected through the side panel), server
validation errors, all node types with default settings, failed run and run again, duplicate,
deactivate, delete, filters, dashboard, secrets, viewer permissions, expired token.

It is **not end-to-end verification of the real stack**: FastAPI request handling, response
serialisation, queued/running polling, delays, schedules and persistence were not exercised. The
adapter and stand-ins were not added to the project.

Fixed during testing: template connections out of approval steps lacked the "approved" branch in the
editor; two ambiguous labels in the builder ("Validate" step vs button, "Name" fields).

## Limitations
* No in-place retry endpoint exists. "Run again" starts a new execution on the current version.
* No API for changing AI provider settings; they are server environment variables.
* No list totals: dashboard run and AI figures cover the latest 200 records.
* No live push (polling), refresh tokens, email/Slack delivery, or user-management screen.
* Step ids cannot be renamed in the editor. No npm lockfile or frontend container.

## Remaining verification
1. `pip install -r requirements-dev.txt`, `docker compose up --build -d`, seed, run `pytest` with
   `TEST_DATABASE_URL`.
2. In `frontend/`: `npm install`, `npm test`, `npm run build`, `npm run dev`; commit the lockfile.
3. Exercise the canvas (drag, drop, connect, delete) and the demo walkthrough in the README.
4. Include one delayed and one scheduled workflow with worker and beat running.
