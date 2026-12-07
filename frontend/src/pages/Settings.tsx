import { useState, type FormEvent } from "react";
import { API_URL, useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { when } from "../lib/format.ts";
import { Async, Badge, Card, Empty, ErrorBox, PageHeader, SuccessBox, useAction } from "../components/ui.tsx";
import { ProviderBadge } from "../components/Layout.tsx";

function Secrets() {
  const { api } = useSession();
  const query = useQuery("secrets", api.listSecrets);
  const action = useAction();
  const [form, setForm] = useState({ name: "", value: "", hosts: "" });
  async function add(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => api.createSecret({ name: form.name, value: form.value, allowed_hosts: form.hosts.split(",").map((h) => h.trim()).filter(Boolean) }), "Secret stored");
    if (ok) { setForm({ name: "", value: "", hosts: "" }); await query.reload(); }
  }
  return (
    <Card title="Integration secrets">
      <div className="p-4">
        <p className="mb-3 text-sm text-slate-600">Encrypted by the backend and never returned. Reference as <code>{"{{secrets.name}}"}</code> in HTTP request headers.</p>
        <ErrorBox error={action.error} /><SuccessBox message={action.message} />
        <form onSubmit={(e) => void add(e)} className="mb-3 grid gap-2 md:grid-cols-4">
          <input aria-label="secret name" className="input" required maxLength={64} pattern="[A-Za-z_]\w{0,63}" placeholder="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <input aria-label="secret value" className="input" type="password" autoComplete="new-password" required maxLength={4000} placeholder="value" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
          <input aria-label="allowed hosts" className="input" required placeholder="allowed hosts, comma separated" value={form.hosts} onChange={(e) => setForm({ ...form, hosts: e.target.value })} />
          <button className="btn btn-primary" disabled={action.busy}>Add secret</button>
        </form>
        <Async query={query}>{(rows) => !rows.length ? <Empty title="No secrets configured" /> :
          <table className="table"><thead><tr><th>Name</th><th>Allowed hosts</th><th>Created</th><th /></tr></thead>
            <tbody>{rows.map((s) => <tr key={s.id}><td className="font-mono">{s.name}</td><td>{s.allowed_hosts.join(", ")}</td><td>{when(s.created_at)}</td>
              <td><button className="btn btn-danger" onClick={() => window.confirm(`Delete secret ${s.name}?`) && void action.run(() => api.deleteSecret(s.id), "Secret deleted").then(() => query.reload())}>Delete</button></td></tr>)}</tbody></table>}
        </Async>
      </div>
    </Card>
  );
}

export default function Settings() {
  const { api, can } = useSession();
  const provider = useQuery("settings-provider", api.llmProvider);
  const workflows = useQuery("settings-workflows", api.allWorkflows);
  const origin = API_URL.replace(/\/api\/v1\/?$/, "");
  return (
    <div className="space-y-4">
      <PageHeader title="Settings and integrations" />
      <Card title="AI provider">
        <div className="space-y-2 p-4 text-sm">
          <Async query={provider}>{(p) => <><ProviderBadge provider={p} /><p>Provider <strong>{p.provider}</strong>, model <strong>{p.model}</strong>.</p></>}</Async>
          <p className="text-slate-600">The API exposes the provider read-only. Change it on the server with <code>LLM_PROVIDER</code>, <code>LLM_MODEL</code> and <code>ANTHROPIC_API_KEY</code>, then restart the API and worker. API keys are never sent to this page.</p>
        </div>
      </Card>
      <Card title="Triggers and webhooks">
        <Async query={workflows}>{(all) => {
          const rows = all.filter((w) => w.definition.triggers.some((t) => t.type !== "manual"));
          return !rows.length ? <Empty title="No webhook, schedule or event triggers" /> :
            <table className="table"><thead><tr><th>Workflow</th><th>State</th><th>Triggers</th><th>Webhook URL</th></tr></thead>
              <tbody>{rows.map((w) => <tr key={w.id}>
                <td><a className="text-indigo-700 underline" href={`#/workflows/${w.id}`}>{w.name}</a></td>
                <td><Badge status={w.is_active ? "active" : "inactive"} /></td>
                <td>{w.definition.triggers.map((t) => t.type === "event" ? `event: ${t.event_type}` : t.type === "schedule" ? `schedule: ${t.cron ?? `every ${t.interval_seconds}s`}` : t.type).join(", ")}</td>
                <td className="break-all font-mono text-xs">{w.definition.triggers.some((t) => t.type === "webhook") ? origin + w.webhook_path : "—"}</td>
              </tr>)}</tbody></table>;
        }}</Async>
        <p className="px-4 py-3 text-xs text-slate-500">Webhook calls must be HMAC-signed (see README). Signing secrets are shown only when created or replaced.</p>
      </Card>
      {can("secret:manage") ? <Secrets /> : <Card title="Integration secrets"><Empty title="Only administrators can manage secrets" /></Card>}
    </div>
  );
}
