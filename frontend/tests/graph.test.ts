import assert from "node:assert/strict";
import { test } from "node:test";
import { addNode, connect, emptyDefinition, layout, removeNodes, withPositions } from "../src/lib/graph.ts";
import { structuralProblems } from "../src/lib/validate.ts";
import { TEMPLATES } from "../src/lib/templates.ts";
import { invoice } from "./helpers.ts";

test("three templates are structurally valid", () => {
  assert.equal(TEMPLATES.length, 3);
  for (const t of TEMPLATES) assert.deepEqual(structuralProblems(t.definition), [], t.name);
});

test("building a workflow: unique ids, branch rules and cycle prevention", () => {
  let d = emptyDefinition();
  assert.ok(structuralProblems(d).length);
  const a = addNode(d, "condition", { x: 0, y: 0 });
  const b = addNode(a.definition, "approval", { x: 1, y: 0 });
  const c = addNode(b.definition, "condition", { x: 2, y: 0 });
  assert.notEqual(a.id, c.id);
  d = c.definition;
  assert.match(connect(d, a.id, b.id, null).error!, /true or false/);
  d = connect(d, a.id, b.id, "true").definition;
  d = connect(d, b.id, c.id, null).definition;
  assert.equal(d.edges[1].branch, "approved");
  assert.match(connect(d, c.id, a.id, "true").error!, /loop/);
  assert.match(connect(d, a.id, b.id, "true").error!, /already/);
  assert.match(connect(d, a.id, a.id, "true").error!, /itself/);
  assert.deepEqual(structuralProblems(d), []);
  assert.equal(removeNodes(d, [b.id]).edges.length, 0);
});

test("validation reports cycles, bad branches and incomplete triggers", () => {
  const d = invoice();
  d.edges.push({ source: "queue_payment", target: "extract" });
  d.edges.push({ source: "needs_review", target: "check", branch: "maybe" });
  d.triggers = [{ type: "event" }, { type: "schedule", interval_seconds: 5 }];
  const text = structuralProblems(d).join("|");
  for (const expected of [/cycle/, /invalid branch/, /event type/, /at least 60/]) assert.match(text, expected);
});

test("auto layout orders steps left to right and keeps saved positions", () => {
  const d = invoice();
  const positions = layout(d);
  for (const e of d.edges) assert.ok(positions[e.source].x < positions[e.target].x);
  d.nodes[0].position = { x: 999, y: 5 };
  assert.deepEqual(withPositions(d).nodes[0].position, { x: 999, y: 5 });
});
