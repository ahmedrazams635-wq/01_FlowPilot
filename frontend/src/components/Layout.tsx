import type { ReactNode } from "react";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { Code, Modal } from "./ui.tsx";
import type { Provider } from "../api/types.ts";

export function ProviderBadge({ provider }: { provider: Provider | undefined }) {
  if (!provider) return <span className="text-xs text-slate-400">AI provider unknown</span>;
  return provider.is_mock
    ? <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-900">Mock AI — no real model</span>
    : <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-900">Live AI: {provider.provider} · {provider.model}</span>;
}

const NAV = [["dashboard", "Dashboard", "#/"], ["workflows", "Workflows", "#/workflows"], ["templates", "Templates", "#/templates"], ["executions", "Executions", "#/executions"], ["approvals", "Approvals", "#/approvals"], ["settings", "Settings", "#/settings"]];
const SECTION: Record<string, string> = { builder: "workflows", execution: "executions" };

export function Layout({ page, children }: { page: string; children: ReactNode }) {
  const { api, user, logout, revealed, reveal } = useSession();
  const provider = useQuery("provider", api.llmProvider);
  const pending = useQuery("pending-count", () => api.listApprovals("pending", 200), () => 15000);
  const active = SECTION[page] ?? page;
  return (
    <div className="flex min-h-full flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col bg-slate-900 text-slate-300 md:w-56">
        <p className="px-5 py-4 text-lg font-semibold text-white">FlowPilot</p>
        <nav className="flex overflow-x-auto md:block">
          {NAV.map(([key, text, href]) => (
            <a key={key} href={href} aria-current={active === key ? "page" : undefined}
              className={`flex items-center justify-between gap-2 px-5 py-2.5 text-sm ${active === key ? "bg-indigo-600 text-white" : "hover:bg-slate-800"}`}>
              {text}
              {key === "approvals" && Boolean(pending.data?.length) && <span className="rounded-full bg-amber-400 px-1.5 text-xs font-bold text-slate-900">{pending.data!.length}</span>}
            </a>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center justify-end gap-3 border-b border-slate-200 bg-white px-5 py-2.5">
          <ProviderBadge provider={provider.data} />
          <span className="text-sm text-slate-600">{user?.email} · {user?.role}</span>
          <button className="btn" onClick={logout}>Sign out</button>
        </div>
        <main className="flex-1 p-5">{children}</main>
      </div>
      {revealed && (
        <Modal title="Webhook signing secret" onClose={() => reveal(null)}>
          <p className="mb-2 text-sm">Copy the secret for <strong>{revealed.workflow}</strong> now. It is shown only once.</p>
          <Code value={revealed.value} />
        </Modal>
      )}
    </div>
  );
}
