import { useCallback, useEffect, useState } from "react";
import type { Definition, NodeTypes, Workflow } from "../api/types.ts";
import { useSession } from "../state/session.tsx";
import { useQuery } from "../lib/useQuery.ts";
import { navigate, setLeaveGuard } from "../lib/router.ts";
import { addNode, connect, emptyDefinition, layout, nodeLabel, removeEdges, removeNodes, updateNode, withPositions } from "../lib/graph.ts";
import { structuralProblems } from "../lib/validate.ts";
import { examplePayloadFor, TEMPLATES } from "../lib/templates.ts";
import FlowCanvas, { DRAG_TYPE } from "../components/FlowCanvas.tsx";
import { NodeInspector, TriggerEditor } from "../components/Inspector.tsx";
import { Async, Badge, ErrorBox, PageHeader, PayloadDialog, SuccessBox, useAction } from "../components/ui.tsx";

export default function Builder({ id, template }: { id: string | null; template?: string }) {
  const { api } = useSession();
  const query = useQuery(`builder:${id}:${template}`, async () => {
    const [nodeTypes, workflow] = await Promise.all([api.nodeTypes(), id ? api.getWorkflow(id) : Promise.resolve(null)]);
    return { nodeTypes, workflow };
  });
  return <Async query={query}>{({ nodeTypes, workflow }) => <Editor key={workflow?.id ?? `new:${template}`} nodeTypes={nodeTypes} initial={workflow} template={template} />}</Async>;
}

export function Editor({ nodeTypes, initial, template }: { nodeTypes: NodeTypes; initial: Workflow | null; template?: string }) {
  const { api, can, reveal } = useSession();
  const source = TEMPLATES.find((t) => t.key === template);
  const [saved, setSaved] = useState(initial);
  const [name, setName] = useState(initial?.name ?? source?.name ?? "Untitled workflow");
  const [description, setDescription] = useState(initial?.description ?? source?.description ?? "");
  const [definition, setDefinition] = useState<Definition>(() => withPositions(initial?.definition ?? source?.definition ?? emptyDefinition()));
  const [selected, setSelected] = useState<string | null>(null);
  const [dirty, setDirty] = useState(!initial && Boolean(source));
  const [invalid, setInvalid] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [revision, setRevision] = useState(0);
  const action = useAction();
  const readOnly = !can("workflow:write");
  const node = definition.nodes.find((n) => n.id === selected);
  const problems = structuralProblems(definition);

  const change = (next: Definition) => { setDefinition(next); setDirty(true); setNotice(null); };
  const onInvalid = useCallback((field: string, bad: boolean) => setInvalid((list) => (bad ? [...new Set([...list, field])] : list.filter((f) => f !== field))), []);

  useEffect(() => {
    setLeaveGuard(dirty ? () => true : null);
    const warn = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => { setLeaveGuard(null); window.removeEventListener("beforeunload", warn); };
  }, [dirty]);

  function add(type: string, position?: { x: number; y: number }) {
    const spots = Object.values(layout(definition));
    const fallback = { x: spots.length ? Math.max(...spots.map((p) => p.x)) + 260 : 40, y: 60 };
    const result = addNode(definition, type, position ?? fallback);
    change(result.definition);
    setSelected(result.id);
  }
  function link(from: string, to: string, branch: string | null) {
    const result = connect(definition, from, to, branch);
    if (result.error) return setNotice(result.error);
    change(result.definition);
  }
  function remove(ids: string[]) {
    change(removeNodes(definition, ids));
    if (selected && ids.includes(selected)) setSelected(null);
  }

  function assertReady() {
    if (invalid.length) throw new Error("Fix the invalid JSON fields before continuing");
    if (!name.trim()) throw new Error("Give the workflow a name");
    if (problems.length) throw new Error(problems.join(". "));
  }
  /** Validate locally and on the server, then create or update. */
  async function persist(): Promise<Workflow> {
    assertReady();
    await api.validate(definition);
    const body = { name: name.trim(), description, definition };
    if (!saved) {
      const { webhook_secret, ...created } = await api.createWorkflow(body);
      reveal({ workflow: created.name, value: webhook_secret });
      setSaved(created); setDirty(false); setLeaveGuard(null);
      return created;
    }
    const updated = await api.updateWorkflow(saved.id, body);
    setSaved(updated); setDirty(false);
    return updated;
  }
  const follow = (w: Workflow) => { if (!initial) navigate(`/workflows/${w.id}`); };

  return (
    <>
      <PageHeader title={saved ? "Edit workflow" : "New workflow"}
        subtitle={saved ? `Version ${saved.current_version}${dirty ? " · unsaved changes" : ""}` : "Not saved yet"}
        actions={<>
          {saved && <span className="self-center"><Badge status={saved.is_active ? "active" : "inactive"} /></span>}
          <button className="btn" disabled={action.busy} onClick={() => void action.run(async () => { assertReady(); await api.validate(definition); }, "Workflow is valid")}>Validate</button>
          {!readOnly && <button className="btn btn-primary" disabled={action.busy} onClick={() => { let w: Workflow; void action.run(async () => { w = await persist(); }, "Saved").then((ok) => ok && follow(w)); }}>Save</button>}
          {!readOnly && <button className="btn" disabled={action.busy} onClick={() => {
            let w: Workflow;
            const activate = !saved?.is_active;
            void action.run(async () => {
              const target = activate && (dirty || !saved) ? await persist() : saved!;
              w = await api.setActive(target.id, activate);
              setSaved(w);
            }, activate ? "Workflow activated" : "Workflow deactivated").then((ok) => ok && follow(w));
          }}>{saved?.is_active ? "Deactivate" : "Activate"}</button>}
          {!readOnly && saved && <button className="btn" disabled={action.busy || dirty} title={dirty ? "Save first" : ""} onClick={() => void action.run(async () => { const copy = await api.duplicateWorkflow(saved.id); reveal({ workflow: copy.name, value: copy.webhook_secret }); navigate(`/workflows/${copy.id}`); })}>Duplicate</button>}
          {!readOnly && saved && <button className="btn" disabled={action.busy} onClick={() => window.confirm("Replace the webhook signing secret? Existing senders will stop working.") && void action.run(async () => { reveal({ workflow: saved.name, value: (await api.rotateWebhookSecret(saved.id)).webhook_secret }); })}>New webhook secret</button>}
          {can("execution:run") && saved && <button className="btn" disabled={dirty} title={dirty ? "Save first" : ""} onClick={() => setRunning(true)}>Run</button>}
        </>} />
      <ErrorBox error={action.error ?? notice} /><SuccessBox message={action.message} />
      {saved?.is_active && dirty && <p className="mb-3 text-sm text-amber-800">This workflow is active: saving applies the new version to future runs immediately.</p>}
      <div className="mb-3 grid gap-3 md:grid-cols-2">
        <label className="label">Name<input className="input" maxLength={200} disabled={readOnly} value={name} onChange={(e) => { setName(e.target.value); setDirty(true); }} /></label>
        <label className="label">Description<input className="input" maxLength={2000} disabled={readOnly} value={description} onChange={(e) => { setDescription(e.target.value); setDirty(true); }} /></label>
      </div>
      <div className="grid gap-3 lg:grid-cols-[11rem_1fr_20rem]">
        <div className="card p-2">
          <p className="label px-1">Steps (drag or click)</p>
          <div className="flex flex-wrap gap-1 lg:block lg:space-y-1">
            {Object.keys(nodeTypes).map((type) => (
              <button key={type} className="btn lg:w-full lg:justify-start" disabled={readOnly} draggable={!readOnly}
                onDragStart={(e) => e.dataTransfer.setData(DRAG_TYPE, type)} onClick={() => add(type)}>{nodeLabel(type)}</button>
            ))}
          </div>
        </div>
        <div className="card h-[34rem] overflow-hidden" data-testid="canvas">
          <FlowCanvas definition={definition} readOnly={readOnly} selectedId={selected}
            onSelect={setSelected}
            onMove={(nodeId, position) => change(updateNode(definition, nodeId, { position }))}
            onConnect={link} onDropType={add}
            onDeleteNodes={(ids) => { setDefinition((d) => removeNodes(d, ids)); setDirty(true); setSelected(null); }}
            onDeleteEdges={(keys) => { setDefinition((d) => removeEdges(d, keys)); setDirty(true); }} />
        </div>
        <div className="card max-h-[34rem] overflow-auto p-3">
          {node ? (
            <NodeInspector key={`${node.id}:${revision}`} node={node} definition={definition} nodeTypes={nodeTypes} disabled={readOnly}
              onChange={(changes) => change(updateNode(definition, node.id, changes))} onDefinition={change}
              onConnect={(target, branch) => link(node.id, target, branch)} onDelete={() => { remove([node.id]); setRevision((r) => r + 1); }} onInvalid={onInvalid} />
          ) : (
            <TriggerEditor triggers={definition.triggers} disabled={readOnly} onChange={(triggers) => change({ ...definition, triggers })} onInvalid={onInvalid} />
          )}
        </div>
      </div>
      <div className="mt-3 text-sm">
        {problems.length ? <ul className="list-disc pl-5 text-amber-800">{problems.map((p, i) => <li key={i}>{p}</li>)}</ul> : <p className="text-slate-500">Structure looks good. The server validates again on save.</p>}
        {saved && definition.triggers.some((t) => t.type === "webhook") && <p className="mt-1 text-slate-600">Webhook path: <code>{saved.webhook_path}</code> (active workflows only)</p>}
      </div>
      {running && saved && <PayloadDialog title={`Run ${saved.name}`} initial={examplePayloadFor(saved.name)} onClose={() => setRunning(false)}
        onSubmit={async (payload) => { const execution = await api.execute(saved.id, payload); navigate(`/executions/${execution.id}`); }} />}
    </>
  );
}
