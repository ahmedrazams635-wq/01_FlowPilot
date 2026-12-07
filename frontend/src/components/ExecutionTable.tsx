import type { Execution, Workflow } from "../api/types.ts";
import { duration, short, when } from "../lib/format.ts";
import { Badge, Empty } from "./ui.tsx";

export const workflowName = (workflows: Workflow[], id: string) => workflows.find((w) => w.id === id)?.name ?? `Deleted workflow (${short(id)})`;

export function ExecutionTable({ executions, workflows }: { executions: Execution[]; workflows: Workflow[] }) {
  if (!executions.length) return <Empty title="No executions yet">Run a workflow to see it here.</Empty>;
  return (
    <table className="table">
      <thead><tr><th>Execution</th><th>Workflow</th><th>Status</th><th>Trigger</th><th>Started</th><th>Duration</th></tr></thead>
      <tbody>
        {executions.map((e) => (
          <tr key={e.id}>
            <td><a className="font-mono text-indigo-700 underline" href={`#/executions/${e.id}`}>{short(e.id)}</a></td>
            <td>{workflowName(workflows, e.workflow_id)}</td>
            <td><Badge status={e.status} /></td>
            <td>{e.trigger_type}</td>
            <td>{when(e.started_at ?? e.created_at)}</td>
            <td>{duration(e.started_at, e.finished_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
