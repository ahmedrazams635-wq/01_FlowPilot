import { TEMPLATES } from "../lib/templates.ts";
import { nodeLabel } from "../lib/graph.ts";
import { useSession } from "../state/session.tsx";
import { navigate } from "../lib/router.ts";
import { ErrorBox, PageHeader, useAction } from "../components/ui.tsx";

export default function Templates() {
  const { api, can, reveal } = useSession();
  const action = useAction();
  return (
    <>
      <PageHeader title="Workflow templates" subtitle="Demonstration automations shipped with FlowPilot" />
      <ErrorBox error={action.error} />
      <div className="grid gap-4 lg:grid-cols-3">
        {TEMPLATES.map((t) => (
          <article key={t.key} className="card flex flex-col p-4">
            <h2 className="font-semibold">{t.name}</h2>
            <p className="mt-1 text-sm text-slate-600">{t.description}</p>
            <ul className="mt-3 list-disc pl-5 text-sm">{t.highlights.map((h) => <li key={h}>{h}</li>)}</ul>
            <p className="mt-3 text-xs text-slate-500">Steps: {t.definition.nodes.map((n) => n.name || nodeLabel(n.type)).join(", ")}</p>
            <p className="mb-4 text-xs text-slate-500">Triggers: {t.definition.triggers.map((x) => x.type).join(", ")}</p>
            <div className="mt-auto flex gap-2">
              {can("workflow:write") ? <>
                <button className="btn btn-primary" disabled={action.busy} onClick={() => void action.run(async () => {
                  const created = await api.createWorkflow({ name: t.name, description: t.description, definition: t.definition });
                  reveal({ workflow: created.name, value: created.webhook_secret });
                  navigate(`/workflows/${created.id}`);
                })}>Create workflow</button>
                <a className="btn" href={`#/workflows/new?template=${t.key}`}>Customize first</a>
              </> : <p className="text-sm text-slate-500">Your role cannot create workflows.</p>}
            </div>
          </article>
        ))}
      </div>
    </>
  );
}
