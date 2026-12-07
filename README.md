# FlowPilot: AI Business Workflow Automation Platform

Portfolio category: **AI Automation Engineering**, project 01. FastAPI backend and automation engine
(Phase 1) with a React web app (Phase 2).

> **Verification status:** engine, services and frontend logic are tested offline. The real FastAPI,
> PostgreSQL, Celery, LangGraph, Docker, Vite build and React Flow canvas have **never been executed**
> (their packages could not be installed where this was built).
> See [PROJECT_REPORT.md](PROJECT_REPORT.md#verification-results).

## What it does
Workflows are graphs of nodes and connections. They are validated, versioned, triggered (manual,
signed webhook, schedule, event), executed in dependency order with retries, delays, cancellation and
human approval, and recorded step by step.

## Stack
Python 3.12+, FastAPI, PostgreSQL, SQLAlchemy, Alembic, Redis, Celery, LangGraph, Pydantic, Pytest,
Docker Compose. Modular monolith.

## Architecture
```
HTTP (app/api) ──> services ──> Store (PostgreSQL | in-memory for tests)
                      │
                      └─> dispatcher ──> Redis ──> Celery worker ──> orchestrator (LangGraph)
Celery beat ──> scheduler tick                                          │
                                                  engine: plan -> execute node (loop)
                                                  adapters: LLM, safe HTTP, notifications
```
* The database is the source of truth. LangGraph drives the plan/execute loop and routes AI and
  action steps; it does not use a LangGraph checkpointer, so pauses survive restarts.
* Workers claim an execution with an atomic compare-and-set and a lease, so duplicate deliveries are
  harmless. The tick (every 15 s) fires schedules, resumes delays and retries, recovers expired
  leases, re-sends lost queue messages and expires approvals.
* A side-effecting step (HTTP, notification) interrupted by a worker crash is marked failed, not repeated.
  Explicit retries are at-least-once: only enable them for requests that are safe to repeat.

## Setup with Docker Compose
```bash
cp .env.example .env      # set SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD
docker compose up --build -d
docker compose run --rm api python -m scripts.seed   # prints demo logins and webhook secrets
```
API: http://localhost:8000, OpenAPI UI: http://localhost:8000/docs (disabled when `ENVIRONMENT=production`).

## Local setup
```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
# export the variables from .env.example (the app does not load .env itself)
alembic upgrade head
python -m scripts.seed
uvicorn app.api.main:create_app --factory --reload
celery -A app.worker.celery_app:celery worker     # on Windows add: --pool=solo
celery -A app.worker.celery_app:celery beat
```
`EXECUTION_MODE=inline` runs executions inside the API request (no worker). Without beat, delays,
backoff retries, schedules and approval expiry do not progress.

Offline demo (needs only `pydantic`, `PyJWT`, `cryptography`; mock AI; in-memory):
```bash
python -m scripts.demo
```

## Frontend setup
Requires Node.js 22+. Start the backend first (above), then:
```bash
cd frontend
cp .env.example .env      # VITE_API_URL, default http://localhost:8000/api/v1
npm install
npm run dev               # http://localhost:5173
npm test                  # logic and component tests
npm run build             # type check + production bundle in dist/
```
The page origin must be listed in `CORS_ORIGINS` (the default includes `http://localhost:5173`).
More detail: [frontend/README.md](frontend/README.md).

## Demo accounts and walkthrough
`python -m scripts.seed` (or the Compose command above) creates `admin@flowpilot.example` and
`approver@flowpilot.example`, plus the three sample workflows, activated. There is no built-in
password: set `SEED_ADMIN_PASSWORD` / `SEED_APPROVER_PASSWORD` in `.env` before seeding (at least 10
characters), or copy the random ones printed once.

1. Sign in as admin. The header shows **Mock AI** unless a real provider is configured.
2. **Workflows → Invoice Review → Run.** The example invoice is pre-filled; start it.
3. The run stops at *awaiting approval*. Sign in as the approver (or stay admin), open **Approvals**,
   and approve or reject.
4. Open the execution to see steps, AI calls, recorded notifications and logs.
5. Repeat with *Lead Processing* and *Customer Email Processing*. **Templates** creates fresh copies.

## Environment variables
| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing key, at least 32 characters (required) |
| `ENCRYPTION_KEY` | Fernet key for stored secrets and webhook secrets (required) |
| `DATABASE_URL`, `REDIS_URL` | PostgreSQL (psycopg 3) and broker |
| `POSTGRES_PASSWORD` | Used by Docker Compose |
| `ENVIRONMENT` | `production` hides the docs UI |
| `EXECUTION_MODE` | `celery` (default) or `inline` |
| `ORCHESTRATOR` | `langgraph` (default) or `local` |
| `TOKEN_TTL_SECONDS` | Access token lifetime (3600) |
| `LLM_PROVIDER` | `mock` (default) or `anthropic` |
| `LLM_MODEL`, `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` | Real provider settings |
| `LLM_INPUT_COST_PER_MTOK`, `LLM_OUTPUT_COST_PER_MTOK` | Optional prices for cost estimates |
| `NOTIFICATION_ADAPTER`, `NOTIFICATION_WEBHOOK_URL` | `outbox` (record only) or `webhook` |
| `HTTP_ALLOWED_PRIVATE_HOSTS` | `host:port` exceptions to SSRF blocking |
| `CORS_ORIGINS` | Comma-separated frontend origins |
| `WEBHOOK_TOLERANCE_SECONDS`, `MAX_BODY_BYTES` | 300 and 262144 (set outside Compose, or add to it) |
| `SEED_ADMIN_PASSWORD`, `SEED_APPROVER_PASSWORD` | Optional; random if unset |

## AI providers
`MockProvider` is deterministic keyword/regex logic, **not a model**. Its outputs carry
`ai.is_mock: true`, drafts start with `[MOCK`, and `/health` reports `llm_is_mock`. Choosing
`anthropic` without a key fails at startup; there is no silent fallback. Model, tokens, latency and
(if prices are configured) estimated cost are stored per successful call. To add a provider,
implement `LLMProvider.complete` and register it in `app/ai/factory.py`.

## Workflow definition
```json
{
  "triggers": [{"type": "manual"}, {"type": "webhook"},
               {"type": "event", "event_type": "lead.created"},
               {"type": "schedule", "cron": "0 9 * * 1"}],
  "nodes": [{"id": "classify", "type": "ai_classify", "name": "Classify",
             "config": {"text": "{{trigger.message}}", "labels": ["sales", "other"]},
             "retry": {"max_attempts": 3, "backoff_seconds": 5}, "timeout_seconds": 30}],
  "edges": []
}
```
Node types: `ai_classify`, `ai_extract`, `ai_generate`, `ai_summarize`, `condition`, `http_request`,
`transform`, `validate`, `delay`, `approval`, `notification`. Full config schemas: `GET /api/v1/node-types`.

* Edges from `condition` need `branch` `true` or `false`; from `approval`, `approved` (default) or `rejected`.
* A node runs when at least one incoming edge is active; otherwise it is skipped. Cycles are rejected.
* Templates: `{{trigger.x}}`, `{{nodes.<upstream id>.output.y}}`, `{{execution.id}}`; add `?` for
  optional values. `{{secrets.NAME}}` works only in HTTP headers. No code is ever evaluated.
* Schedules use UTC cron or `interval_seconds` (minimum 60); missed slots collapse into one run.
* `timeout_seconds` applies to network calls (LLM, HTTP, webhook notification).

## Sample workflows (`app/samples/`)
| File | Flow |
|---|---|
| `lead_processing.json` | classify → priority → condition → sales CRM or triage queue |
| `customer_email.json` | classify → draft → **approval** → send, or log rejection |
| `invoice_review.json` | extract → validate and flag → **approval** if needed → payment queue |

Each file includes an `example_payload`. With the default `outbox` adapter nothing is really sent.

## API
All under `/api/v1`, `Authorization: Bearer <token>` except login and webhooks.

| Method and path | Role |
|---|---|
| `POST /auth/login`, `GET /auth/me` | public / any |
| `GET, POST /users`, `PATCH /users/{id}` | admin |
| `GET /node-types`, `POST /workflows/validate` | any |
| `GET /workflows`, `GET /workflows/{id}`, `GET /workflows/{id}/versions` | any |
| `POST /workflows`, `PATCH, DELETE /workflows/{id}` | editor, admin |
| `POST /workflows/{id}/duplicate`, `/activate`, `/deactivate`, `/webhook-secret` | editor, admin |
| `POST /workflows/{id}/execute` (optional `Idempotency-Key`) | editor, admin |
| `GET /executions`, `/executions/{id}`, `/executions/{id}/logs` | any |
| `POST /executions/{id}/cancel` | editor, admin |
| `GET /approvals`, `/approvals/{id}` | any |
| `POST /approvals/{id}/decision` | the approval's `approver_role`, or admin |
| `POST /events` | editor, admin |
| `POST /webhooks/{token}` | HMAC signature |
| `GET, POST /secrets`, `DELETE /secrets/{id}` | admin |
| `GET /notifications`, `/llm/calls`, `/llm/provider` | any |
| `GET /audit` | admin |
| `GET /health` (no prefix) | public |

### Calling a webhook
The workflow must be active and have a `webhook` trigger.
```python
import hashlib, hmac, json, time, urllib.request
body = json.dumps({"email": "a@b.co", "message": "pricing"}).encode()
ts, key = str(int(time.time())), "lead-1001"
sig = "sha256=" + hmac.new(SECRET.encode(), f"{ts}.{key}.".encode() + body, hashlib.sha256).hexdigest()
urllib.request.urlopen(urllib.request.Request("http://localhost:8000" + WEBHOOK_PATH, body, {
    "X-FlowPilot-Timestamp": ts, "X-FlowPilot-Signature": sig, "Idempotency-Key": key}))
```
A repeat returns 200 with the original execution; the same key with a different body returns 409.
Without a key, identical bodies are treated as duplicates permanently.

## Security notes
scrypt password hashes; short-lived JWTs; roles checked in the service layer; secrets encrypted at
rest, write-only and bound to destination hosts; log and response redaction; SSRF protection with DNS
pinning, port allow-list, no redirects and response size cap.

Known limits: login throttling is per process; no API-wide rate limiting; no refresh tokens;
execution payloads and outputs are stored unencrypted (API views mask sensitive-looking keys, so an
HTTP response field named like a credential is masked in views); editors may use any stored secret
against its allowed hosts; self-approval is not prevented; there is no TLS termination in Compose.

## Tests
```bash
pytest                 # API, LangGraph and PostgreSQL tests skip if dependencies are missing
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/flowpilot_test pytest
ruff check .
```
