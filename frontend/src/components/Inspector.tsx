import type { Definition, NodeDef, NodeTypes, TriggerDef } from "../api/types.ts";
import { branchesFor, edgeKey, nodeLabel, removeEdges } from "../lib/graph.ts";
import { ParsedField, SchemaForm } from "./SchemaForm.tsx";

const OPERATORS = ["eq", "ne", "gt", "gte", "lt", "lte", "contains", "not_contains", "in", "exists", "empty"];
type Clause = { left: unknown; op: string; right?: unknown };
type Invalid = (field: string, invalid: boolean) => void;

function parseValue(text: string): unknown {
  try { return JSON.parse(text); } catch { return text; }
}
const showValue = (v: unknown) => (v === undefined || v === null ? "" : typeof v === "string" ? v : JSON.stringify(v));

export function ConditionForm({ config, disabled, onChange }: { config: Record<string, unknown>; disabled?: boolean; onChange: (c: Record<string, unknown>) => void }) {
  const mode = Array.isArray(config.any) && (config.any as unknown[]).length ? "any" : "all";
  const clauses = (config[mode] ?? []) as Clause[];
  const save = (next: Clause[], group = mode) => onChange({ [group]: next });
  const edit = (i: number, change: Partial<Clause>) => save(clauses.map((c, j) => (j === i ? { ...c, ...change } : c)));
  return (
    <div className="space-y-2">
      <label className="label">Match
        <select className="input" disabled={disabled} value={mode} onChange={(e) => save(clauses, e.target.value as "all" | "any")}>
          <option value="all">all of these</option><option value="any">any of these</option>
        </select>
      </label>
      {clauses.map((clause, i) => (
        <div key={i} className="space-y-1 rounded border border-slate-200 p-2">
          <input aria-label={`clause ${i + 1} value`} className="input" disabled={disabled} value={showValue(clause.left)} onChange={(e) => edit(i, { left: e.target.value })} />
          <select aria-label={`clause ${i + 1} operator`} className="input" disabled={disabled} value={clause.op} onChange={(e) => edit(i, { op: e.target.value })}>
            {OPERATORS.map((o) => <option key={o}>{o}</option>)}
          </select>
          {clause.op !== "exists" && clause.op !== "empty" && (
            <input aria-label={`clause ${i + 1} compare to`} className="input" disabled={disabled} placeholder="compare to" value={showValue(clause.right)} onChange={(e) => edit(i, { right: parseValue(e.target.value) })} />
          )}
          {!disabled && clauses.length > 1 && <button className="text-xs text-rose-700 underline" onClick={() => save(clauses.filter((_, j) => j !== i))}>Remove</button>}
        </div>
      ))}
      {!disabled && <button className="btn" onClick={() => save([...clauses, { left: "", op: "eq", right: "" }])}>Add rule</button>}
    </div>
  );
}

export function NodeInspector({ node, definition, nodeTypes, disabled, onChange, onDefinition, onConnect, onDelete, onInvalid }: {
  node: NodeDef; definition: Definition; nodeTypes: NodeTypes; disabled?: boolean;
  onChange: (changes: Partial<NodeDef>) => void; onDefinition: (d: Definition) => void;
  onConnect: (target: string, branch: string | null) => void; onDelete: () => void; onInvalid: Invalid;
}) {
  const retry = node.retry ?? { max_attempts: 1, backoff_seconds: 0 };
  const number = (name: string, value: number, set: (n: number) => void) => (
    <label className="label">{name}
      <input type="number" className="input" disabled={disabled} value={value} onChange={(e) => set(Number(e.target.value))} />
    </label>
  );
  const outgoing = definition.edges.filter((e) => e.source === node.id);
  const schema = nodeTypes[node.type];
  return (
    <div className="space-y-3">
      <div>
        <p className="text-xs font-bold uppercase text-indigo-600">{nodeLabel(node.type)}</p>
        <p className="text-xs text-slate-500">Step id: <code>{node.id}</code></p>
      </div>
      <label className="label">Step name<input className="input" disabled={disabled} value={node.name ?? ""} onChange={(e) => onChange({ name: e.target.value })} /></label>
      {node.type === "condition"
        ? <ConditionForm config={node.config} disabled={disabled} onChange={(config) => onChange({ config })} />
        : schema
          ? <SchemaForm schema={schema} config={node.config} disabled={disabled} onChange={(config) => onChange({ config })} onInvalid={onInvalid} />
          : <ParsedField name="config" mode="json" value={node.config} disabled={disabled} onValue={(v) => onChange({ config: (v ?? {}) as Record<string, unknown> })} onInvalid={onInvalid} />}
      <p className="text-xs text-slate-500">Use <code>{"{{trigger.field}}"}</code> or <code>{"{{nodes.step_id.output.field}}"}</code> to read data.</p>
      <details>
        <summary className="cursor-pointer text-xs font-semibold text-slate-600">Retries and timeout</summary>
        <div className="mt-2 grid grid-cols-3 gap-2">
          {number("Attempts", retry.max_attempts, (n) => onChange({ retry: { ...retry, max_attempts: n } }))}
          {number("Backoff (s)", retry.backoff_seconds, (n) => onChange({ retry: { ...retry, backoff_seconds: n } }))}
          {number("Timeout (s)", node.timeout_seconds ?? 30, (n) => onChange({ timeout_seconds: n }))}
        </div>
      </details>
      <div>
        <span className="label">Connections to next steps</span>
        {outgoing.length === 0 && <p className="text-xs text-slate-500">None</p>}
        {outgoing.map((e) => (
          <div key={edgeKey(e)} className="flex justify-between text-sm">
            <span>{e.branch ? `${e.branch} → ` : "→ "}{e.target}</span>
            {!disabled && <button className="text-xs text-rose-700 underline" onClick={() => onDefinition(removeEdges(definition, [edgeKey(e)]))}>Remove</button>}
          </div>
        ))}
        {!disabled && branchesFor(node.type).map((branch) => (
          <select key={branch ?? "out"} aria-label={`connect ${branch ?? "next"}`} className="input mt-1" value="" onChange={(e) => e.target.value && onConnect(e.target.value, branch)}>
            <option value="">Connect {branch ? `“${branch}” branch` : "next"} to…</option>
            {definition.nodes.filter((n) => n.id !== node.id).map((n) => <option key={n.id} value={n.id}>{n.name || n.id}</option>)}
          </select>
        ))}
      </div>
      {!disabled && <button className="btn btn-danger w-full" onClick={onDelete}>Delete step</button>}
    </div>
  );
}

export function TriggerEditor({ triggers, disabled, onChange, onInvalid }: { triggers: TriggerDef[]; disabled?: boolean; onChange: (t: TriggerDef[]) => void; onInvalid: Invalid }) {
  const edit = (i: number, change: Partial<TriggerDef>) => onChange(triggers.map((t, j) => (j === i ? { ...t, ...change } : t)));
  return (
    <div className="space-y-2">
      <span className="label">Triggers</span>
      {triggers.map((t, i) => (
        <div key={`${i}-${t.type}`} className="space-y-1 rounded border border-slate-200 p-2">
          <div className="flex gap-2">
            <select aria-label={`trigger ${i + 1} type`} className="input" disabled={disabled} value={t.type}
              onChange={(e) => {
                const type = e.target.value as TriggerDef["type"];
                onChange(triggers.map((old, j) => (j === i ? { type, ...(type === "schedule" ? { interval_seconds: 3600 } : {}), ...(type === "event" ? { event_type: "example.event" } : {}) } : old)));
              }}>
              {["manual", "webhook", "schedule", "event"].map((o) => <option key={o}>{o}</option>)}
            </select>
            {!disabled && <button className="btn" onClick={() => onChange(triggers.filter((_, j) => j !== i))}>Remove</button>}
          </div>
          {t.type === "event" && <input aria-label="event type" className="input" disabled={disabled} value={t.event_type ?? ""} onChange={(e) => edit(i, { event_type: e.target.value })} />}
          {t.type === "schedule" && (
            <>
              <input aria-label="cron" className="input" disabled={disabled} placeholder="cron, e.g. 0 9 * * 1-5" value={t.cron ?? ""} onChange={(e) => edit(i, { cron: e.target.value || null, interval_seconds: e.target.value ? null : 3600 })} />
              <input aria-label="interval seconds" className="input" type="number" disabled={disabled || Boolean(t.cron)} placeholder="interval in seconds" value={t.interval_seconds ?? ""} onChange={(e) => edit(i, { interval_seconds: e.target.value ? Number(e.target.value) : null })} />
              <ParsedField name="schedule payload" mode="json" value={t.payload ?? {}} disabled={disabled} onValue={(v) => edit(i, { payload: (v ?? {}) as Record<string, unknown> })} onInvalid={onInvalid} />
            </>
          )}
        </div>
      ))}
      {!disabled && <button className="btn" onClick={() => onChange([...triggers, { type: "manual" }])}>Add trigger</button>}
    </div>
  );
}
