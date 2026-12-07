import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "../api/client.ts";
import { label, statusStyle } from "../lib/status.ts";
import { parseObject, pretty } from "../lib/format.ts";
import type { QueryState } from "../lib/useQuery.ts";

export const Badge = ({ status, text }: { status: string; text?: string }) => (
  <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium capitalize ring-1 ${statusStyle(status)}`}>{text ?? label(status)}</span>
);

export const PageHeader = ({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) => (
  <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
    <div>
      <h1 className="text-xl font-semibold">{title}</h1>
      {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
    </div>
    {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
  </header>
);

export function ErrorBox({ error, onRetry }: { error: Error | string | null | undefined; onRetry?: () => void }) {
  if (!error) return null;
  const details = error instanceof ApiError ? error.details : [];
  return (
    <div role="alert" className="mb-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
      <div className="flex justify-between gap-3">
        <span>{typeof error === "string" ? error : error.message}</span>
        {onRetry && <button className="font-semibold underline" onClick={onRetry}>Try again</button>}
      </div>
      {details.length > 0 && <ul className="mt-1 list-disc pl-5">{details.map((d, i) => <li key={i}>{String(d)}</li>)}</ul>}
    </div>
  );
}

export const SuccessBox = ({ message }: { message: string | null }) =>
  message ? <div role="status" className="mb-3 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{message}</div> : null;

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="px-4 py-10 text-center">
    <p className="font-medium text-slate-700">{title}</p>
    {children && <div className="mt-1 text-sm text-slate-500">{children}</div>}
  </div>
);

export const Loading = () => <p role="status" className="px-4 py-8 text-center text-sm text-slate-500">Loading…</p>;

/** Standard loading / error / content states for a query. */
export function Async<T>({ query, children }: { query: QueryState<T>; children: (data: T) => ReactNode }) {
  return (
    <>
      <ErrorBox error={query.error} onRetry={() => void query.reload()} />
      {query.data !== undefined ? children(query.data) : query.loading ? <Loading /> : null}
    </>
  );
}

export const Card = ({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) => (
  <section className="card overflow-hidden">
    {title && (
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
        <h2 className="text-sm font-semibold">{title}</h2>
        {actions}
      </div>
    )}
    <div className="overflow-x-auto">{children}</div>
  </section>
);

export const Stat = ({ label: name, value, hint }: { label: string; value: ReactNode; hint?: string }) => (
  <div className="card px-4 py-3">
    <p className="text-xs font-semibold text-slate-500">{name}</p>
    <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
    {hint && <p className="text-xs text-slate-500">{hint}</p>}
  </div>
);

export const Code = ({ value }: { value: unknown }) => (
  <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-900 p-3 text-xs text-slate-100">{typeof value === "string" ? value : pretty(value)}</pre>
);

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div role="dialog" aria-modal="true" aria-label={title} className="card max-h-full w-full max-w-xl overflow-auto p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="btn" onClick={onClose}>Close</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function PayloadDialog({ title, initial, onClose, onSubmit }: {
  title: string; initial: Record<string, unknown>; onClose: () => void; onSubmit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [text, setText] = useState(pretty(initial));
  const [error, setError] = useState<Error | string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit() {
    const parsed = parseObject(text);
    if (!parsed.value) return setError(parsed.error!);
    setBusy(true);
    setError(null);
    try { await onSubmit(parsed.value); } catch (e) { setError(e as Error); setBusy(false); }
  }
  return (
    <Modal title={title} onClose={onClose}>
      <ErrorBox error={error} />
      <label className="label" htmlFor="payload">Trigger payload (JSON)</label>
      <textarea id="payload" className="input h-56 font-mono" value={text} onChange={(e) => setText(e.target.value)} />
      <div className="mt-3 flex justify-end">
        <button className="btn btn-primary" disabled={busy} onClick={() => void submit()}>{busy ? "Starting…" : "Start execution"}</button>
      </div>
    </Modal>
  );
}

/** Runs an action with busy and error state; returns false if it failed. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  async function run(action: () => Promise<unknown>, success?: string): Promise<boolean> {
    setBusy(true); setError(null); setMessage(null);
    try {
      await action();
      if (success) setMessage(success);
      return true;
    } catch (e) {
      setError(e as Error);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, message, run, setError };
}
