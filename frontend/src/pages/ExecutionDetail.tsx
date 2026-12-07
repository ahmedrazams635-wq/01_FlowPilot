import { useMemo, useState } from "react";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { navigate } from "../lib/router.ts";
import { isFinal, pollDelay } from "../lib/status.ts";
import { containsMask, cost, duration, short, when } from "../lib/format.ts";
import FlowCanvas from "../components/FlowCanvas.tsx";
import { Async, Badge, Card, Code, Empty, ErrorBox, PageHeader, PayloadDialog, SuccessBox, useAction } from "../components/ui.tsx";
import type { Definition, Step } from "../api/types.ts";

export default function ExecutionDetail({ id }: { id: string }) {
  const { api, can } = useSession();
  const query = useQuery(`execution:${id}`, async () => {
    const execution = await api.getExecution(id);
    const [logs, calls, notifications] = await Promise.all([api.executionLogs(id), api.llmCalls(id, 200), api.notifications(id, 200)]);
    return { execution, logs, calls, notifications };
  }, (d) => pollDelay(d?.execution.status));
  const workflowId = query.data?.execution.workflow_id;
  const version = query.data?.execution.version;
  const graph = useQuery(`version:${workflowId}:${version}`, async () => {
    if (!workflowId) return null;
    const [workflow, versions] = await Promise.all([api.getWorkflow(workflowId), api.versions(workflowId)]);
    return { name: workflow.name, definition: versions.find((v) => v.version === version)?.definition ?? null };
  });
  const action = useAction();
  const [rerun, setRerun] = useState(false);
  const steps = query.data?.execution.steps;
  const statusKey = JSON.stringify(steps?.map((s) => [s.node_id, s.status]) ?? []);
  const statuses = useMemo<Record<string, string>>(() => Object.fromEntries(JSON.parse(statusKey)), [statusKey]);
  const definitionKey = JSON.stringify(graph.data?.definition ?? null);
  const definition = useMemo<Definition | null>(() => JSON.parse(definitionKey), [definitionKey]);

  return (
    <Async query={query}>{({ execution: e, logs, calls, notifications }) => (
      <div className="space-y-4">
        <PageHeader title={`${graph.data?.name ?? "Workflow"} — run ${short(e.id)}`}
          subtitle={`Version ${e.version} · ${e.trigger_type} trigger · started ${when(e.started_at ?? e.created_at)} · duration ${duration(e.started_at, e.finished_at)}`}
          actions={<>
            <Badge status={e.status} />
            <button className="btn" onClick={() => void query.reload()}>Refresh</button>
            {can("execution:run") && !isFinal(e.status) && <button className="btn btn-danger" disabled={action.busy || e.cancel_requested} onClick={() => void action.run(async () => { await api.cancelExecution(e.id); await query.reload(); }, "Cancellation requested")}>Cancel</button>}
            {can("execution:run") && isFinal(e.status) && graph.data && <button className="btn" onClick={() => setRerun(true)}>Run again with this input</button>}
            {e.status === "awaiting_approval" && <a className="btn btn-primary" href="#/approvals">Review approval</a>}
          </>} />
        <ErrorBox error={action.error} /><SuccessBox message={action.message} />
        <ErrorBox error={e.error} />
        {e.status === "failed" && <p className="text-sm text-slate-600">The API has no in-place retry. “Run again” starts a new execution of the current workflow version.</p>}
        {e.resume_at && e.status === "waiting" && <p className="text-sm text-amber-800">Resumes at {when(e.resume_at)}</p>}
        <Card title={`Workflow graph (version ${e.version})`}>
          {definition ? <div className="h-80"><FlowCanvas definition={definition} readOnly statuses={statuses} /></div>
            : <Empty title={graph.loading ? "Loading graph…" : "Graph unavailable"}>{graph.error?.message}</Empty>}
        </Card>
        <Card title="Steps">
          {!e.steps?.length ? <Empty title="No steps have run yet">If this stays queued, check that the worker is running.</Empty> :
            <div className="divide-y divide-slate-100">{e.steps.map((s: Step) => (
              <details key={s.id} className="px-4 py-2">
                <summary className="flex cursor-pointer flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium">{s.node_id}</span><span className="text-slate-500">{s.node_type}</span><Badge status={s.status} />
                  <span className="text-xs text-slate-500">{s.attempts ? `${s.attempts} attempt(s)` : ""} · {duration(s.started_at, s.finished_at)}{s.branch ? ` · branch ${s.branch}` : ""}</span>
                </summary>
                <div className="mt-2 space-y-2">
                  <ErrorBox error={s.error} />
                  <p className="label">Input</p><Code value={s.input} />
                  <p className="label">Output</p><Code value={s.output} />
                </div>
              </details>
            ))}</div>}
        </Card>
        <Card title="Trigger payload"><div className="p-3"><Code value={e.trigger_payload} /></div></Card>
        <Card title="AI usage">
          {!calls.length ? <Empty title="No AI calls recorded" /> :
            <table className="table"><thead><tr><th>Step</th><th>Provider</th><th>Model</th><th>Latency</th><th>Tokens in / out</th><th>Est. cost</th></tr></thead>
              <tbody>{calls.map((c) => <tr key={c.id}><td>{c.node_id}</td><td>{c.provider}{c.is_mock ? " (mock)" : ""}</td><td>{c.model}</td><td>{c.latency_ms} ms</td><td>{c.input_tokens ?? "—"} / {c.output_tokens ?? "—"}</td><td>{cost(c.estimated_cost_usd)}</td></tr>)}</tbody></table>}
        </Card>
        <Card title="Notifications">
          {!notifications.length ? <Empty title="No notifications recorded" /> :
            <table className="table"><thead><tr><th>Channel</th><th>Recipient</th><th>Subject and message</th><th>Delivery</th></tr></thead>
              <tbody>{notifications.map((n) => <tr key={n.id}><td>{n.channel}</td><td>{n.recipient}</td><td><strong>{n.subject}</strong><p className="whitespace-pre-wrap">{n.message}</p></td><td>{n.delivered ? "Delivered" : "Recorded only"}</td></tr>)}</tbody></table>}
        </Card>
        <Card title="Logs">
          {!logs.length ? <Empty title="No log entries" /> :
            <table className="table"><thead><tr><th>Time</th><th>Level</th><th>Step</th><th>Message</th></tr></thead>
              <tbody>{logs.map((l) => <tr key={l.id}><td className="whitespace-nowrap">{when(l.created_at)}</td><td>{l.level}</td><td>{l.node_id ?? "—"}</td><td>{l.message}</td></tr>)}</tbody></table>}
        </Card>
        {rerun && <PayloadDialog title="Run again with this input" initial={e.trigger_payload} onClose={() => setRerun(false)}
          onSubmit={async (payload) => {
            if (containsMask(payload)) throw new Error("Some values were masked (***) by the API. Replace them before running.");
            const next = await api.execute(e.workflow_id, payload);
            setRerun(false); navigate(`/executions/${next.id}`);
          }} />}
      </div>
    )}</Async>
  );
}
