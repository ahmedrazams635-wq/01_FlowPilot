# FlowPilot web app

React 19, TypeScript, Vite, Tailwind CSS 4, React Flow (`@xyflow/react`).

> `npm install`, `npm run build` and the real React Flow canvas have **not been run** yet; there is no
> lockfile. See `../PROJECT_REPORT.md`.

## Setup
```bash
cp .env.example .env    # VITE_API_URL=http://localhost:8000/api/v1
npm install
npm run dev             # http://localhost:5173
npm test
npm run build
```
`VITE_` variables are public. Never put keys or secrets in them.

## Layout
| Path | Content |
|---|---|
| `src/api/` | Typed client for the Phase 1 endpoints, error mapping |
| `src/lib/` | Workflow editing, validation, statistics, router, data hook, templates |
| `src/state/session.tsx` | Login, permissions, one-time webhook secret |
| `src/components/FlowCanvas.tsx` | The only React Flow dependency |
| `src/pages/` | Dashboard, workflows, builder, templates, executions, approvals, settings |
| `tests/` | `node:test` unit and server-rendered component tests |

State is kept small on purpose: React state, one context for the session, and a `useQuery` hook with
polling. The token is kept in `sessionStorage`; a 401 returns to the login page.

## Using the builder
Drag a step onto the canvas (or click it). Connect steps by dragging between handles, or with
"Connect … to" in the side panel. Select a step to configure it; click empty canvas to edit triggers.
Delete/Backspace removes the selection. **Validate** and **Save** check the definition on the server.

Templates are imported from `../app/samples/*.json`, so build the frontend from inside the full project.
