import { useState } from "react";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { label } from "../lib/status.ts";
import { Async, Card, PageHeader } from "../components/ui.tsx";
import { ExecutionTable } from "../components/ExecutionTable.tsx";

const STATUSES = ["queued", "running", "waiting", "awaiting_approval", "succeeded", "failed", "rejected", "cancelled"];
const SIZE = 25;

export default function Executions() {
  const { api } = useSession();
  const [filter, setFilter] = useState({ status: "", workflow_id: "", offset: 0 });
  const workflows = useQuery("exec-workflows", api.allWorkflows);
  const query = useQuery(`executions:${JSON.stringify(filter)}`, () => api.listExecutions({ ...filter, limit: SIZE }), () => 5000);
  return (
    <>
      <PageHeader title="Executions" subtitle="History and live status" actions={<button className="btn" onClick={() => void query.reload()}>Refresh</button>} />
      <div className="mb-3 flex flex-wrap gap-2">
        <select aria-label="status filter" className="input max-w-52" value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value, offset: 0 })}>
          <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <select aria-label="workflow filter" className="input max-w-72" value={filter.workflow_id} onChange={(e) => setFilter({ ...filter, workflow_id: e.target.value, offset: 0 })}>
          <option value="">All workflows</option>{workflows.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
      </div>
      <Async query={query}>{(rows) => (
        <>
          <Card><ExecutionTable executions={rows} workflows={workflows.data ?? []} /></Card>
          <div className="mt-3 flex justify-end gap-2">
            <button className="btn" disabled={filter.offset === 0} onClick={() => setFilter({ ...filter, offset: Math.max(0, filter.offset - SIZE) })}>Newer</button>
            <button className="btn" disabled={rows.length < SIZE} onClick={() => setFilter({ ...filter, offset: filter.offset + SIZE })}>Older</button>
          </div>
        </>
      )}</Async>
    </>
  );
}
