import { useState } from "react";
import type { Workflow } from "../api/types.ts";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { navigate } from "../lib/router.ts";
import { when } from "../lib/format.ts";
import { examplePayloadFor } from "../lib/templates.ts";
import { Async, Badge, Card, Empty, ErrorBox, PageHeader, PayloadDialog, SuccessBox, useAction } from "../components/ui.tsx";

export default function Workflows() {
  const { api, can, reveal } = useSession();
  const query = useQuery("workflows", api.allWorkflows);
  const action = useAction();
  const [running, setRunning] = useState<Workflow | null>(null);
  const [search, setSearch] = useState("");
  const act = (fn: () => Promise<unknown>, message: string) => action.run(async () => { await fn(); await query.reload(); }, message);
  return (
    <>
      <PageHeader title="Workflows" subtitle="Create, run and manage automations"
        actions={can("workflow:write") && <><a className="btn" href="#/templates">From template</a><a className="btn btn-primary" href="#/workflows/new">New workflow</a></>} />
      <ErrorBox error={action.error} /><SuccessBox message={action.message} />
      <input aria-label="search workflows" className="input mb-3 max-w-xs" placeholder="Search by name" value={search} onChange={(e) => setSearch(e.target.value)} />
      <Async query={query}>
        {(all) => {
          const rows = all.filter((w) => w.name.toLowerCase().includes(search.toLowerCase()));
          return (
            <Card>
              {rows.length === 0 ? <Empty title={all.length ? "No workflows match" : "No workflows yet"}>Start from a template or a blank canvas.</Empty> : (
                <table className="table">
                  <thead><tr><th>Name</th><th>State</th><th>Steps</th><th>Version</th><th>Updated</th><th>Actions</th></tr></thead>
                  <tbody>
                    {rows.map((w) => (
                      <tr key={w.id}>
                        <td><a className="font-medium text-indigo-700 underline" href={`#/workflows/${w.id}`}>{w.name}</a><p className="max-w-md text-xs text-slate-500">{w.description}</p></td>
                        <td><Badge status={w.is_active ? "active" : "inactive"} /></td>
                        <td>{w.definition.nodes.length}</td>
                        <td>v{w.current_version}</td>
                        <td>{when(w.updated_at)}</td>
                        <td>
                          <div className="flex flex-wrap gap-1">
                            {can("execution:run") && <button className="btn" onClick={() => setRunning(w)}>Run</button>}
                            {can("workflow:write") && <>
                              <button className="btn" disabled={action.busy} onClick={() => void act(() => api.setActive(w.id, !w.is_active), w.is_active ? "Workflow deactivated" : "Workflow activated")}>{w.is_active ? "Deactivate" : "Activate"}</button>
                              <button className="btn" disabled={action.busy} onClick={() => void act(async () => { const copy = await api.duplicateWorkflow(w.id); reveal({ workflow: copy.name, value: copy.webhook_secret }); }, "Workflow duplicated")}>Duplicate</button>
                              <button className="btn btn-danger" disabled={action.busy} onClick={() => window.confirm(`Delete “${w.name}”? Unfinished runs are cancelled; history is kept.`) && void act(() => api.deleteWorkflow(w.id), "Workflow deleted")}>Delete</button>
                            </>}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          );
        }}
      </Async>
      {running && (
        <PayloadDialog title={`Run ${running.name}`} initial={examplePayloadFor(running.name)} onClose={() => setRunning(null)}
          onSubmit={async (payload) => { const execution = await api.execute(running.id, payload); navigate(`/executions/${execution.id}`); }} />
      )}
    </>
  );
}
