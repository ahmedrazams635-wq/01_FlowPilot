// Fast structural checks while editing. POST /workflows/validate stays authoritative.
import type { Definition } from "../api/types.ts";
import { branchesFor } from "./graph.ts";

export function structuralProblems(definition: Definition): string[] {
  const problems: string[] = [];
  const { nodes, edges, triggers } = definition;
  if (nodes.length === 0) problems.push("Add at least one step");
  if (nodes.length > 100) problems.push("A workflow can have at most 100 steps");
  const types = new Map(nodes.map((n) => [n.id, n.type]));
  if (types.size !== nodes.length) problems.push("Step ids must be unique");
  for (const edge of edges) {
    const type = types.get(edge.source);
    if (!type || !types.has(edge.target)) problems.push(`Connection ${edge.source} → ${edge.target} refers to a missing step`);
    else if (!branchesFor(type).includes(edge.branch ?? null)) problems.push(`Connection ${edge.source} → ${edge.target} has an invalid branch`);
  }
  const incoming = new Map(nodes.map((n) => [n.id, 0]));
  for (const e of edges) if (incoming.has(e.target) && incoming.has(e.source)) incoming.set(e.target, incoming.get(e.target)! + 1);
  const queue = [...incoming].filter(([, count]) => count === 0).map(([id]) => id);
  let visited = 0;
  while (queue.length) {
    const id = queue.pop()!;
    visited++;
    for (const e of edges) {
      if (e.source !== id || !incoming.has(e.target)) continue;
      incoming.set(e.target, incoming.get(e.target)! - 1);
      if (incoming.get(e.target) === 0) queue.push(e.target);
    }
  }
  if (visited < incoming.size) problems.push("Workflow contains a cycle");
  for (const t of triggers) {
    if (t.type === "event" && !t.event_type) problems.push("Event trigger needs an event type");
    if (t.type === "schedule") {
      if (Boolean(t.cron) === (t.interval_seconds != null)) problems.push("Schedule trigger needs exactly one of cron or interval");
      if (t.interval_seconds != null && t.interval_seconds < 60) problems.push("Schedule interval must be at least 60 seconds");
    }
  }
  return problems;
}
