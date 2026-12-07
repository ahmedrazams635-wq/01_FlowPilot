import assert from "node:assert/strict";
import { test } from "node:test";
import { containsMask, parseObject } from "../src/lib/format.ts";
import { fieldKind, parseFlex, setKey } from "../src/lib/schema.ts";
import { aiStats, executionStats } from "../src/lib/stats.ts";
import { pollDelay } from "../src/lib/status.ts";
import { parseRoute } from "../src/lib/router.ts";
import type { Execution, LlmCall } from "../src/api/types.ts";

test("execution and AI statistics", () => {
  const runs = ["succeeded", "succeeded", "succeeded", "failed", "running", "cancelled"].map((status) => ({ status }) as Execution);
  assert.deepEqual(executionStats(runs), { total: 6, succeeded: 3, failed: 1, other: 1, inProgress: 1, successRate: 75 });
  assert.equal(executionStats([]).successRate, null);
  const call = { is_mock: true, latency_ms: 10, input_tokens: null, output_tokens: null, estimated_cost_usd: null } as LlmCall;
  assert.equal(aiStats([call]).cost, null, "unknown cost is not shown as zero");
  assert.equal(aiStats([call, { ...call, latency_ms: 30, estimated_cost_usd: 0.5 }]).avgLatencyMs, 20);
});

test("polling stops on final states", () => {
  assert.equal(pollDelay("running"), 2000);
  assert.equal(pollDelay("awaiting_approval"), 8000);
  assert.equal(pollDelay("failed"), null);
});

test("payload and form value parsing", () => {
  assert.ok(parseObject("[1]").error);
  assert.deepEqual(parseObject('{"a":1}').value, { a: 1 });
  assert.equal(containsMask({ a: { token: "***" } }), true);
  assert.equal(parseFlex("{{trigger.a}}").value, "{{trigger.a}}");
  assert.deepEqual(parseFlex('{"a":1}').value, { a: 1 });
  assert.ok(parseFlex("{bad").error);
  assert.deepEqual(setKey({ a: 1, b: 2 }, "b", "", false), { a: 1 });
  assert.equal(fieldKind("labels", { type: "array", items: { type: "string" } }).kind, "stringlist");
  assert.equal(fieldKind("x", { anyOf: [{ type: "integer" }, { type: "null" }] }).kind, "number");
  assert.equal(fieldKind("details", { title: "Details" }).kind, "flex");
});

test("routes", () => {
  assert.deepEqual(parseRoute("#/workflows/new?template=invoice_review"), { page: "builder", id: null, template: "invoice_review" });
  assert.deepEqual(parseRoute("#/executions/abc"), { page: "execution", id: "abc" });
  assert.deepEqual(parseRoute("#/nonsense"), { page: "dashboard" });
});
