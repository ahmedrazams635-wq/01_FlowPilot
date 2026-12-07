import { PAGE_MAX } from "../api/client.ts";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { aiStats, executionStats, workflowStats } from "../lib/stats.ts";
import { cost } from "../lib/format.ts";
import { Async, Card, PageHeader, Stat } from "../components/ui.tsx";
import { ExecutionTable } from "../components/ExecutionTable.tsx";

export default function Dashboard() {
  const { api } = useSession();
  const query = useQuery("dashboard", async () => {
    const [workflows, executions, approvals, calls] = await Promise.all([
      api.allWorkflows(), api.listExecutions({ limit: PAGE_MAX }), api.listApprovals("pending", PAGE_MAX), api.llmCalls(undefined, PAGE_MAX),
    ]);
    return { workflows, executions, approvals, calls };
  }, () => 10000);
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Workflow health at a glance" actions={<button className="btn" onClick={() => void query.reload()}>Refresh</button>} />
      <Async query={query}>
        {({ workflows, executions, approvals, calls }) => {
          const w = workflowStats(workflows);
          const e = executionStats(executions);
          const ai = aiStats(calls);
          const scope = executions.length === PAGE_MAX ? `latest ${PAGE_MAX} executions` : "all executions";
          return (
            <div className="space-y-5">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Total workflows" value={w.total} />
                <Stat label="Active" value={w.active} />
                <Stat label="Inactive" value={w.inactive} />
                <Stat label="Pending approvals" value={approvals.length} />
                <Stat label="Successful runs" value={e.succeeded} hint={scope} />
                <Stat label="Failed runs" value={e.failed} hint={scope} />
                <Stat label="Success rate" value={e.successRate === null ? "—" : `${e.successRate}%`} hint="succeeded of succeeded + failed" />
                <Stat label="In progress" value={e.inProgress} hint={`${e.other} rejected or cancelled`} />
              </div>
              <Card title={calls.length === PAGE_MAX ? `AI usage (latest ${PAGE_MAX} calls)` : "AI usage"}>
                <div className="grid grid-cols-2 gap-3 p-4 lg:grid-cols-4">
                  <Stat label="AI calls" value={ai.calls} hint={`${ai.mockCalls} by the mock provider`} />
                  <Stat label="Average latency" value={ai.avgLatencyMs === null ? "—" : `${ai.avgLatencyMs} ms`} />
                  <Stat label="Tokens" value={ai.tokens ?? "—"} hint={ai.tokens === null ? "not reported" : "input + output"} />
                  <Stat label="Estimated cost" value={ai.cost === null ? "—" : cost(ai.cost)} hint={ai.cost === null ? "no pricing data" : `${ai.pricedCalls} priced calls`} />
                </div>
              </Card>
              <Card title="Recent executions" actions={<a className="text-sm text-indigo-700 underline" href="#/executions">View all</a>}>
                <ExecutionTable executions={executions.slice(0, 8)} workflows={workflows} />
              </Card>
            </div>
          );
        }}
      </Async>
    </>
  );
}
