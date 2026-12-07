import type { JsonSchema } from "../api/types.ts";

export type FieldKind = "enum" | "text" | "longtext" | "number" | "stringlist" | "flex" | "json";
const LONG = ["text", "prompt", "system", "instructions", "message"];

export function fieldKind(name: string, schema: JsonSchema): { kind: FieldKind; options?: string[] } {
  const concrete = schema.anyOf?.filter((s) => s.type !== "null");
  const s = concrete?.length === 1 ? concrete[0] : schema;
  if (s.enum) return { kind: "enum", options: s.enum };
  if (s.type === "string") return { kind: LONG.includes(name) ? "longtext" : "text" };
  if (s.type === "integer" || s.type === "number") return { kind: "number" };
  if (s.type === "array" && s.items?.type === "string") return { kind: "stringlist" };
  if (!s.type && !s.$ref && !s.anyOf) return { kind: "flex" }; // `Any`: template text or JSON
  return { kind: "json" };
}

/** `Any` fields: objects and arrays are written as JSON, everything else is kept as text. */
export function parseFlex(text: string): { value?: unknown; error?: string } {
  const trimmed = text.trim();
  if (trimmed.startsWith("[") || (trimmed.startsWith("{") && !trimmed.startsWith("{{"))) {
    try {
      return { value: JSON.parse(trimmed) };
    } catch (error) {
      return { error: `Invalid JSON: ${(error as Error).message}` };
    }
  }
  return { value: text };
}

export function setKey(config: Record<string, unknown>, key: string, value: unknown, required: boolean): Record<string, unknown> {
  const next = { ...config };
  if (!required && (value === undefined || value === "")) delete next[key];
  else next[key] = value ?? "";
  return next;
}
