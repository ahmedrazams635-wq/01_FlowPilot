import { useState } from "react";
import type { Approval } from "../api/types.ts";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { pollDelay } from "../lib/status.ts";
import { short, when } from "../lib/format.ts";
import { Async, Badge, Card, Code, Empty, ErrorBox, PageHeader, SuccessBox, useAction } from "../components/ui.tsx";

export const mayDecide = (role: string | undefined, approval: Approval) =>
  approval.status === "pending" && (role === "admin" || role === approval.required_role);

export function ApprovalCard({ approval, role, busy, onDecide }: { approval: Approval; role?: string; busy?: boolean; onDecide: (d: "approved" | "rejected", comment: string) => void }) {
  const [comment, setComment] = useState("");
  return (
    <Card>
      <div className="space-y-2 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">{approval.title}</h2><Badge status={approval.status} /></div>
        <p className="text-xs text-slate-500">
          Execution <a className="font-mono text-indigo-700 underline" href={`#/executions/${approval.execution_id}`}>{short(approval.execution_id)}</a> · step {approval.node_id} · requires {approval.required_role} · requested {when(approval.created_at)}
          {approval.expires_at && ` · expires ${when(approval.expires_at)}`}
        </p>
        <Code value={approval.details} />
        {mayDecide(role, approval) ? (
          <div className="flex flex-wrap gap-2">
            <input aria-label="decision comment" className="input min-w-48 flex-1" maxLength={2000} placeholder="Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
            <button className="btn btn-primary" disabled={busy} onClick={() => onDecide("approved", comment)}>Approve</button>
            <button className="btn btn-danger" disabled={busy} onClick={() => onDecide("rejected", comment)}>Reject</button>
          </div>
        ) : approval.status === "pending"
          ? <p className="text-sm text-slate-500">Your role cannot decide this request.</p>
          : <p className="text-sm text-slate-600">Decided {when(approval.decided_at)}{approval.comment ? `: ${approval.comment}` : ""}</p>}
      </div>
    </Card>
  );
}

export default function Approvals() {
  const { api, user } = useSession();
  const [tab, setTab] = useState("pending");
  const query = useQuery(`approvals:${tab}`, () => api.listApprovals(tab, 100), () => 8000);
  const action = useAction();
  const [follow, setFollow] = useState<string | null>(null);
  const result = useQuery(`follow:${follow}`, async () => (follow ? api.getExecution(follow) : null), (d) => pollDelay(d?.status));

  async function decide(a: Approval, decision: "approved" | "rejected", comment: string) {
    const ok = await action.run(() => api.decide(a.id, decision, comment), `Request ${decision}`);
    if (ok) setFollow(a.execution_id);
    await query.reload(); // also after a 409: someone else may have decided
  }
  return (
    <>
      <PageHeader title="Approval inbox" subtitle="Workflows waiting for a human decision"
        actions={["pending", "all"].map((t) => <button key={t} className={`btn ${tab === t ? "btn-primary" : ""}`} onClick={() => setTab(t)}>{t === "all" ? "History" : "Pending"}</button>)} />
      <ErrorBox error={action.error} /><SuccessBox message={action.message} />
      {result.data && <p className="mb-3 flex items-center gap-2 text-sm">Execution <a className="font-mono text-indigo-700 underline" href={`#/executions/${result.data.id}`}>{short(result.data.id)}</a> is now <Badge status={result.data.status} /></p>}
      <Async query={query}>{(rows) => rows.length === 0
        ? <Card><Empty title={tab === "pending" ? "Nothing is waiting for approval" : "No approvals yet"} /></Card>
        : <div className="space-y-3">{rows.map((a) => <ApprovalCard key={a.id} approval={a} role={user?.role} busy={action.busy} onDecide={(d, c) => void decide(a, d, c)} />)}</div>}
      </Async>
    </>
  );
}
