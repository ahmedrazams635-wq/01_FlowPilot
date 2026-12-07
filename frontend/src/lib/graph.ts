// Pure editing operations on the Phase 1 workflow definition. The definition is the only editor state.
import type { Definition, EdgeDef, NodeDef } from "../api/types.ts";

export const NODE_LABELS: Record<string, string> = {
  ai_classify: "AI classify",
  ai_extract: "AI extract",
  ai_generate: "AI generate",
  ai_summarize: "AI summarize",
  condition: "Condition",
  http_request: "HTTP request",
  transform: "Transform",
  validate: "Validate data",
  delay: "Delay",
  approval: "Approval",
  notification: "Notification",
};
export const nodeLabel = (type: string) => NODE_LABELS[type] ?? type;

export function defaultConfig(type: string): Record<string, unknown> {
  switch (type) {
    case "ai_classify": return { text: "{{trigger.text}}", labels: ["positive", "negative"] };
    case "ai_extract": return { text: "{{trigger.text}}", fields: [{ name: "value", type: "string" }] };
    case "ai_generate": return { prompt: "Write a short reply to: {{trigger.text}}" };
    case "ai_summarize": return { text: "{{trigger.text}}", max_words: 80 };
    case "condition": return { all: [{ left: "{{trigger.value}}", op: "exists" }] };
    case "http_request": return { method: "GET", url: "https://example.com" };
    case "transform": return { fields: { value: { value: "{{trigger.value}}", op: "none" } } };
    case "validate": return { record: "{{trigger}}", required: [] };
    case "delay": return { seconds: 60 };
    case "approval": return { title: "Approval required", approver_role: "approver" };
    case "notification": return { channel: "log", recipient: "team", message: "Workflow update" };
    default: return {};
  }
}

export function branchesFor(type: string): (string | null)[] {
  if (type === "condition") return ["true", "false"];
  if (type === "approval") return ["approved", "rejected"];
  return [null];
}

/** Mirror of the server rule: an unlabelled connection out of an approval means "approved". */
export function normalize(definition: Definition): Definition {
  const approvals = new Set(definition.nodes.filter((n) => n.type === "approval").map((n) => n.id));
  return { ...definition, edges: definition.edges.map((e) => (approvals.has(e.source) && !e.branch ? { ...e, branch: "approved" } : e)) };
}

export const emptyDefinition = (): Definition => ({ nodes: [], edges: [], triggers: [{ type: "manual" }] });

export function nextId(definition: Definition, type: string): string {
  const base = type.replace(/^ai_/, "").replace(/[^A-Za-z0-9]/g, "_");
  const used = new Set(definition.nodes.map((n) => n.id));
  for (let n = 1; ; n++) if (!used.has(`${base}_${n}`)) return `${base}_${n}`;
}

export function addNode(definition: Definition, type: string, position: { x: number; y: number }): { definition: Definition; id: string } {
  const id = nextId(definition, type);
  const node: NodeDef = { id, type, name: nodeLabel(type), config: defaultConfig(type), position };
  return { id, definition: { ...definition, nodes: [...definition.nodes, node] } };
}

export const updateNode = (definition: Definition, id: string, changes: Partial<NodeDef>): Definition => ({
  ...definition,
  nodes: definition.nodes.map((n) => (n.id === id ? { ...n, ...changes } : n)),
});

export const removeNodes = (definition: Definition, ids: string[]): Definition => ({
  ...definition,
  nodes: definition.nodes.filter((n) => !ids.includes(n.id)),
  edges: definition.edges.filter((e) => !ids.includes(e.source) && !ids.includes(e.target)),
});

export const edgeKey = (e: EdgeDef) => `${e.source}|${e.branch ?? ""}|${e.target}`;

export const removeEdges = (definition: Definition, keys: string[]): Definition => ({
  ...definition,
  edges: definition.edges.filter((e) => !keys.includes(edgeKey(e))),
});

function reaches(edges: EdgeDef[], from: string, to: string): boolean {
  const seen = new Set<string>();
  const stack = [from];
  while (stack.length) {
    const current = stack.pop()!;
    if (current === to) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    for (const edge of edges) if (edge.source === current) stack.push(edge.target);
  }
  return false;
}

export function connect(definition: Definition, source: string, target: string, branch: string | null): { definition: Definition; error?: string } {
  const from = definition.nodes.find((n) => n.id === source);
  if (!from || !definition.nodes.some((n) => n.id === target)) return { definition, error: "Both ends of a connection must be existing steps" };
  if (source === target) return { definition, error: "A step cannot connect to itself" };
  const allowed = branchesFor(from.type);
  const chosen = from.type === "approval" && branch === null ? "approved" : branch;
  if (!allowed.includes(chosen)) return { definition, error: `${nodeLabel(from.type)} connections must use: ${allowed.join(" or ")}` };
  const edge: EdgeDef = { source, target, branch: chosen };
  if (definition.edges.some((e) => edgeKey(e) === edgeKey(edge))) return { definition, error: "These steps are already connected" };
  if (reaches(definition.edges, target, source)) return { definition, error: "That connection would create a loop; workflows cannot contain cycles" };
  return { definition: { ...definition, edges: [...definition.edges, edge] } };
}

/** Positions for definitions without them (the samples): columns by longest path from a start step. */
export function layout(definition: Definition): Record<string, { x: number; y: number }> {
  const depth: Record<string, number> = Object.fromEntries(definition.nodes.map((n) => [n.id, 0]));
  for (let pass = 0; pass < definition.nodes.length; pass++) {
    let changed = false;
    for (const e of definition.edges) {
      if (e.source in depth && e.target in depth && depth[e.target] < depth[e.source] + 1 && depth[e.source] + 1 < definition.nodes.length) {
        depth[e.target] = depth[e.source] + 1;
        changed = true;
      }
    }
    if (!changed) break;
  }
  const rows: Record<number, number> = {};
  const result: Record<string, { x: number; y: number }> = {};
  for (const node of definition.nodes) {
    const column = depth[node.id];
    const row = rows[column] ?? 0;
    rows[column] = row + 1;
    result[node.id] = node.position ?? { x: 40 + column * 260, y: 60 + row * 130 };
  }
  return result;
}

export const withPositions = (definition: Definition): Definition => {
  const positions = layout(definition);
  return { ...definition, nodes: definition.nodes.map((n) => ({ ...n, position: positions[n.id] })) };
};
