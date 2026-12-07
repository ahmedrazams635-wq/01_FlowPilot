export const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "—");

export function duration(start: string | null | undefined, end: string | null | undefined): string {
  if (!start || !end) return "—";
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (ms < 0 || Number.isNaN(ms)) return "—";
  if (ms < 1000) return `${ms} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  return `${Math.floor(ms / 60_000)} min ${Math.round((ms % 60_000) / 1000)} s`;
}

export const short = (id: string) => id.slice(0, 8);
export const pretty = (value: unknown) => JSON.stringify(value ?? null, null, 2);
export const cost = (usd: number | null) => (usd === null ? "not available" : `$${usd.toFixed(4)}`);

export function parseObject(text: string): { value?: Record<string, unknown>; error?: string } {
  try {
    const value: unknown = JSON.parse(text.trim() || "{}");
    if (value === null || typeof value !== "object" || Array.isArray(value)) return { error: "Enter a JSON object, such as {\"key\": \"value\"}" };
    return { value: value as Record<string, unknown> };
  } catch (error) {
    return { error: `Invalid JSON: ${(error as Error).message}` };
  }
}

/** The API masks sensitive values as "***"; such a payload must not be sent back as real input. */
export function containsMask(value: unknown): boolean {
  if (typeof value === "string") return value.includes("***");
  if (value && typeof value === "object") return Object.values(value).some(containsMask);
  return false;
}
