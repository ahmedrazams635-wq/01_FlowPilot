import type { Execution, LlmCall, Workflow } from "../api/types.ts";

export function workflowStats(workflows: Workflow[]) {
  const active = workflows.filter((w) => w.is_active).length;
  return { total: workflows.length, active, inactive: workflows.length - active };
}

export function executionStats(executions: Execution[]) {
  const count = (...statuses: string[]) => executions.filter((e) => statuses.includes(e.status)).length;
  const succeeded = count("succeeded");
  const failed = count("failed");
  return {
    total: executions.length,
    succeeded,
    failed,
    other: count("rejected", "cancelled"),
    inProgress: count("queued", "running", "waiting", "awaiting_approval"),
    successRate: succeeded + failed ? Math.round((succeeded / (succeeded + failed)) * 100) : null,
  };
}

export function aiStats(calls: LlmCall[]) {
  const priced = calls.filter((c) => c.estimated_cost_usd !== null);
  const tokens = calls.filter((c) => c.input_tokens !== null || c.output_tokens !== null);
  return {
    calls: calls.length,
    mockCalls: calls.filter((c) => c.is_mock).length,
    avgLatencyMs: calls.length ? Math.round(calls.reduce((sum, c) => sum + c.latency_ms, 0) / calls.length) : null,
    tokens: tokens.length ? tokens.reduce((sum, c) => sum + (c.input_tokens ?? 0) + (c.output_tokens ?? 0), 0) : null,
    cost: priced.length ? priced.reduce((sum, c) => sum + (c.estimated_cost_usd ?? 0), 0) : null,
    pricedCalls: priced.length,
  };
}
