export const FINAL = ["succeeded", "failed", "rejected", "cancelled"];
export const isFinal = (status: string) => FINAL.includes(status);

/** Polling delay in ms (HANDOFF: 2 s while queued/running, slower while paused, none when final). */
export function pollDelay(status: string | undefined): number | null {
  if (!status || isFinal(status)) return null;
  return status === "queued" || status === "running" ? 2000 : 8000;
}

export const STATUS_STYLE: Record<string, string> = {
  succeeded: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  approved: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  active: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  failed: "bg-rose-50 text-rose-800 ring-rose-200",
  rejected: "bg-rose-50 text-rose-800 ring-rose-200",
  running: "bg-sky-50 text-sky-800 ring-sky-200",
  queued: "bg-sky-50 text-sky-800 ring-sky-200",
  retrying: "bg-amber-50 text-amber-800 ring-amber-200",
  waiting: "bg-amber-50 text-amber-800 ring-amber-200",
  awaiting_approval: "bg-amber-50 text-amber-800 ring-amber-200",
  pending: "bg-amber-50 text-amber-800 ring-amber-200",
};
export const statusStyle = (status: string) => STATUS_STYLE[status] ?? "bg-slate-100 text-slate-600 ring-slate-200";
export const label = (value: string) => value.replace(/_/g, " ");
