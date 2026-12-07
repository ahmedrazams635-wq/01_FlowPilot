# FlowPilot handoff

**Phase 2 (2026-12-03):** frontend added in `frontend/`, docs and report written. Current verification
status and remaining steps are in [PROJECT_REPORT.md](PROJECT_REPORT.md). The Phase 1 notes follow.

---

# FlowPilot handoff (Phase 1 → Phase 2)

## Architecture
Modular monolith: `app/api` (HTTP) → `app/services` (rules and permissions) → `app/store`.
`app/engine` runs executions; `app/worker` is Celery. PostgreSQL holds all state. Details: README.

## Completed (written; see verification for what has run)
Workflow CRUD, duplicate, activate/deactivate, soft delete, versions, validation · manual, webhook,
schedule and event triggers · 11 node types · retries, backoff, delays, cancellation, crash recovery ·
approvals with expiry and audit trail · auth, 4 roles, encrypted secrets, SSRF guard, redaction ·
mock and Anthropic providers with usage tracking · outbox and webhook notifications · REST API ·
Alembic migration, seed, 3 samples, Docker Compose, tests.

Not included: frontend, refresh tokens, pagination totals, live push updates, email/Slack delivery
(only `outbox` and generic `webhook`), master tracker row, final ZIP.

## Important files
| Path | Content |
|---|---|
| `app/domain/workflow.py` | Definition schema, node configs, validation |
| `app/engine/runner.py`, `nodes.py`, `orchestrator.py` | Engine, node handlers, LangGraph graph |
| `app/services/` | Auth, workflows, executions, approvals, triggers, secrets, scheduler |
| `app/store/` | `base.py` contract, `sql.py`, `models.py`, `memory.py` |
| `app/core/safe_http.py`, `security.py`, `redaction.py` | Security primitives |
| `app/api/` | App factory `main.py`, `schemas.py`, routes |
| `migrations/sql/0001_initial_up.sql` | Schema (run by Alembic) |
| `app/container.py`, `app/config.py` | Wiring and settings |

## API endpoints
See the table in README ("API"). OpenAPI at `/openapi.json`.

## Verification status
Environment: cloud sandbox, Python 3.13, no package installs, no Docker daemon.

| Check | Result |
|---|---|
| `pytest` | **111 passed**, 0 failed; 7 written tests not run (next two rows) |
| Skipped: `tests/test_api.py` (whole file, 5 test functions) | NOT RUN: fastapi missing |
| Skipped: LangGraph test, PostgreSQL store test | NOT RUN: langgraph, sqlalchemy missing |
| `python -m scripts.demo` (3 samples, mock AI, in-memory store, local orchestrator) | passed |
| `ruff check`, `ruff format` | clean |
| All files compiled with Python 3.12 | ok (tests themselves ran on 3.13) |
| Migration SQL on real PostgreSQL 16: up, down, up; unique, check and compare-and-set probes | ok (via psql, not Alembic) |
| Model columns/nullability vs. that schema | 116/116 match (static comparison) |
| `docker compose config` | valid; images never built or started |
| FastAPI app, `SqlStore`, Alembic runner, Celery/Redis, LangGraph, Dockerfile | **never executed** |
| Anthropic adapter | tested against a local fake server only; no real API call |

### First thing to do in Phase 2
In an environment with package access:
1. `pip install -r requirements-dev.txt`
2. `docker compose up --build -d`, then seed.
3. `TEST_DATABASE_URL=... pytest` against an empty migrated database; expect no skips.
4. Run each sample through `/docs` with the worker and beat running; include one delay and one schedule.
5. Fix whatever fails, then pin exact dependency versions.

## Frontend integration steps
1. Base URL `http://localhost:8000/api/v1`. Put the frontend origin in `CORS_ORIGINS`.
2. Generate a typed client from `http://localhost:8000/openapi.json`. Responses are plain dicts without
   response models, so response types must be hand-written (or add Pydantic response models first).
3. Login: `POST /auth/login {email,password}` → `{access_token, expires_in}`. Send as Bearer. Call
   `GET /auth/me` for `role` and `permissions`; hide actions accordingly. On 401 return to login.
4. Errors are always `{"error":{"code","message","details":[]}}` (401, 403, 404, 409, 413, 422, 429).
5. Dashboard: `GET /workflows`, `GET /executions?status=`, `GET /approvals`, `GET /llm/provider`.
   Show a visible "Mock AI" badge when `is_mock` is true. Lists use `limit`/`offset`, no totals.
6. Editor: build node forms from `GET /node-types` (JSON Schema). Nodes accept `position {x,y}`.
   Save with `PATCH /workflows/{id} {definition}` (a changed definition creates a new version).
   Call `POST /workflows/validate` for inline errors (`error.details`).
7. `webhook_secret` appears only in create, duplicate and rotate responses: show it once.
8. Run: `POST /workflows/{id}/execute {"payload":{}}`. Poll `GET /executions/{id}` every 2 s while
   `queued` or `running`, slower while `waiting` or `awaiting_approval`. Final states:
   `succeeded`, `failed`, `rejected`, `cancelled`. Steps: `pending`, `running`, `retrying`,
   `waiting`, `succeeded`, `failed`, `skipped`, `rejected`. A node with no step record has not run.
   For historical runs, draw the graph from `GET /workflows/{id}/versions` matching `version`.
9. Approvals inbox: `GET /approvals` (`?status=all` for history); show `title`, `details`;
   `POST /approvals/{id}/decision {"decision":"approved"|"rejected","comment":""}`; handle 409.
10. Timeline: `/executions/{id}/logs`, `/notifications?execution_id=`, `/llm/calls?execution_id=`.
11. Pre-fill "Run" forms from `example_payload` in `app/samples/*.json` (not exposed by the API yet).

## Tracker and packaging (Phase 2)
Category **AI Automation Engineering** (separate from AI & Machine Learning), project 01, folder
`AI_Automation_projects/01_FlowPilot`. Add the tracker entry and create the ZIP only after verification.
