// The only module that depends on React Flow. Everything it edits lives in the workflow definition.
import {
  Background, Controls, Handle, Position, ReactFlow, ReactFlowProvider, useEdgesState, useNodesState, useReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect, type DragEvent } from "react";
import type { Definition } from "../api/types.ts";
import { branchesFor, edgeKey, layout, nodeLabel } from "../lib/graph.ts";
import { label, statusStyle } from "../lib/status.ts";

export const DRAG_TYPE = "application/flowpilot-node";

export interface CanvasProps {
  definition: Definition;
  readOnly?: boolean;
  selectedId?: string | null;
  statuses?: Record<string, string>;
  onSelect?: (id: string | null) => void;
  onMove?: (id: string, position: { x: number; y: number }) => void;
  onConnect?: (source: string, target: string, branch: string | null) => void;
  onDeleteNodes?: (ids: string[]) => void;
  onDeleteEdges?: (keys: string[]) => void;
  onDropType?: (type: string, position: { x: number; y: number }) => void;
}

type StepData = { title: string; kind: string; type: string; status?: string; connectable: boolean };
type StepNode = Node<StepData, "step">;

function Step({ data, selected }: NodeProps<StepNode>) {
  const branches = branchesFor(data.type);
  return (
    <div className={`w-52 rounded-lg border bg-white px-3 py-2 shadow-sm ${selected ? "border-indigo-600 ring-2 ring-indigo-200" : "border-slate-300"}`}>
      <Handle type="target" position={Position.Left} isConnectable={data.connectable} />
      <p className="text-[10px] font-bold uppercase text-indigo-600">{data.kind}</p>
      <p className="truncate text-sm font-medium">{data.title}</p>
      {data.status && <span className={`mt-1 inline-block rounded-full px-2 text-[10px] capitalize ring-1 ${statusStyle(data.status)}`}>{label(data.status)}</span>}
      {branches.map((branch, i) => (
        <Handle key={branch ?? "out"} type="source" position={Position.Right} id={branch ?? undefined}
          isConnectable={data.connectable} title={branch ?? "next"}
          style={{ top: `${((i + 1) * 100) / (branches.length + 1)}%` }} />
      ))}
      {branches.length > 1 && <p className="mt-1 text-right text-[10px] text-slate-500">{branches.join(" / ")}</p>}
    </div>
  );
}
const nodeTypes = { step: Step };

function Canvas(props: CanvasProps) {
  const { definition, readOnly, selectedId, statuses } = props;
  const [nodes, setNodes, onNodesChange] = useNodesState<StepNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const flow = useReactFlow();

  useEffect(() => {
    const positions = layout(definition);
    setNodes((previous) => definition.nodes.map((n) => ({
      ...previous.find((p) => p.id === n.id),
      id: n.id,
      type: "step" as const,
      position: positions[n.id],
      selected: n.id === selectedId,
      data: { title: n.name || n.id, kind: nodeLabel(n.type), type: n.type, status: statuses?.[n.id], connectable: !readOnly },
    })));
    setEdges((previous) => definition.edges.map((e) => ({
      id: edgeKey(e),
      source: e.source,
      target: e.target,
      sourceHandle: e.branch ?? null,
      label: e.branch ?? undefined,
      selected: previous.find((p) => p.id === edgeKey(e))?.selected,
    })));
  }, [definition, selectedId, statuses, readOnly, setNodes, setEdges]);

  function drop(event: DragEvent) {
    event.preventDefault();
    const type = event.dataTransfer.getData(DRAG_TYPE);
    if (type) props.onDropType?.(type, flow.screenToFlowPosition({ x: event.clientX, y: event.clientY }));
  }

  return (
    <ReactFlow
      nodes={nodes} edges={edges} nodeTypes={nodeTypes}
      onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
      onNodeClick={(_, node) => props.onSelect?.(node.id)}
      onPaneClick={() => props.onSelect?.(null)}
      onNodeDragStop={(_, node) => props.onMove?.(node.id, node.position)}
      onConnect={(c) => props.onConnect?.(c.source, c.target, c.sourceHandle ?? null)}
      onNodesDelete={(deleted) => props.onDeleteNodes?.(deleted.map((n) => n.id))}
      onEdgesDelete={(deleted) => props.onDeleteEdges?.(deleted.map((e) => e.id))}
      onDrop={drop}
      onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; }}
      nodesDraggable={!readOnly} nodesConnectable={!readOnly}
      deleteKeyCode={readOnly ? null : ["Delete", "Backspace"]}
      fitView fitViewOptions={{ maxZoom: 1 }}
    >
      <Background />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

export default function FlowCanvas(props: CanvasProps) {
  return <ReactFlowProvider><Canvas {...props} /></ReactFlowProvider>;
}
