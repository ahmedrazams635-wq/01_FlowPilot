// Node configuration forms generated from GET /node-types (JSON Schema).
import { useEffect, useId, useState } from "react";
import type { JsonSchema } from "../api/types.ts";
import { fieldKind, parseFlex, setKey } from "../lib/schema.ts";
import { pretty } from "../lib/format.ts";

type Invalid = (field: string, invalid: boolean) => void;

export function ParsedField({ name, value, mode, disabled, onValue, onInvalid }: {
  name: string; value: unknown; mode: "flex" | "json"; disabled?: boolean; onValue: (v: unknown) => void; onInvalid: Invalid;
}) {
  const [text, setText] = useState(() => (value === undefined ? "" : typeof value === "string" && mode === "flex" ? value : pretty(value)));
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  useEffect(() => () => onInvalid(id, false), []); // eslint-disable-line react-hooks/exhaustive-deps
  function change(next: string) {
    setText(next);
    let result: { value?: unknown; error?: string };
    if (!next.trim()) result = { value: undefined };
    else if (mode === "flex") result = parseFlex(next);
    else {
      try { result = { value: JSON.parse(next) }; } catch (e) { result = { error: `Invalid JSON: ${(e as Error).message}` }; }
    }
    setError(result.error ?? null);
    onInvalid(id, Boolean(result.error));
    if (!result.error) onValue(result.value);
  }
  return (
    <>
      <textarea aria-label={name} className="input h-28 font-mono text-xs" value={text} disabled={disabled} onChange={(e) => change(e.target.value)} />
      {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
    </>
  );
}

export function SchemaForm({ schema, config, disabled, onChange, onInvalid }: {
  schema: JsonSchema; config: Record<string, unknown>; disabled?: boolean;
  onChange: (config: Record<string, unknown>) => void; onInvalid: Invalid;
}) {
  return (
    <div className="space-y-3">
      {Object.entries(schema.properties ?? {}).map(([name, property]) => {
        const required = schema.required?.includes(name) ?? false;
        const { kind, options } = fieldKind(name, property);
        const value = config[name];
        const set = (v: unknown) => onChange(setKey(config, name, v, required));
        const common = { "aria-label": name, className: "input", disabled };
        return (
          <div key={name}>
            <span className="label">{property.title ?? name}{required && <span className="text-rose-600"> *</span>}</span>
            {kind === "enum" && (
              <select {...common} value={String(value ?? property.default ?? "")} onChange={(e) => set(e.target.value)}>
                {options!.map((o) => <option key={o}>{o}</option>)}
              </select>
            )}
            {kind === "text" && <input {...common} value={String(value ?? "")} onChange={(e) => set(e.target.value)} />}
            {kind === "longtext" && <textarea {...common} className="input h-24" value={String(value ?? "")} onChange={(e) => set(e.target.value)} />}
            {kind === "number" && (
              <input {...common} type="number" value={value === undefined || value === null ? "" : String(value)}
                placeholder={property.default == null ? "" : String(property.default)}
                onChange={(e) => set(e.target.value === "" ? undefined : Number(e.target.value))} />
            )}
            {kind === "stringlist" && (
              <textarea {...common} className="input h-20" placeholder="One per line" value={Array.isArray(value) ? value.join("\n") : ""}
                onChange={(e) => set(e.target.value === "" ? (required ? [] : undefined) : e.target.value.split("\n"))} />
            )}
            {(kind === "flex" || kind === "json") && (
              <ParsedField name={name} mode={kind} value={value} disabled={disabled} onValue={set} onInvalid={onInvalid} />
            )}
          </div>
        );
      })}
    </div>
  );
}
