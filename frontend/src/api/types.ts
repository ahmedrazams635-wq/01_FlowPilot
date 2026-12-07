// Hand-written from the Phase 1 services (the API returns plain dicts without response models).
export type Role = "admin" | "editor" | "approver" | "viewer";
export type Json = unknown;

export interface Me { id: string; email: string; role: Role; permissions: string[] }

export interface NodeDef {
  id: string;
  type: string;
  name?: string;
  config: Record<string, Json>;
  retry?: { max_attempts: number; backoff_seconds: number };
  timeout_seconds?: number;
  position?: { x: number; y: number } | null;
}
export interface EdgeDef { source: string; target: string; branch?: string | null }
export interface TriggerDef {
  type: "manual" | "webhook" | "schedule" | "event";
  event_type?: string | null;
  cron?: string | null;
  interval_seconds?: number | null;
  payload?: Record<string, Json>;
}
export interface Definition { nodes: NodeDef[]; edges: EdgeDef[]; triggers: TriggerDef[] }

export interface Workflow {
  id: string;
  name: string;
  description: string;
  is_active: boolean;
  current_version: number;
  owner_id: string;
  created_at: string;
  updated_at: string;
  webhook_path: string;
  definition: Definition;
}
export type WorkflowWithSecret = Workflow & { webhook_secret: string };
export interface WorkflowVersion { version: number; definition: Definition; created_at: string }

export type ExecutionStatus =
  | "queued" | "running" | "waiting" | "awaiting_approval"
  | "succeeded" | "failed" | "rejected" | "cancelled";

export interface Step {
  id: string;
  node_id: string;
  node_type: string;
  status: string;
  attempts?: number;
  input?: Json;
  output?: Json;
  error?: string | null;
  branch?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}
export interface Execution {
  id: string;
  workflow_id: string;
  version: number;
  status: ExecutionStatus;
  trigger_type: string;
  trigger_payload: Record<string, Json>;
  cancel_requested: boolean;
  resume_at: string | null;
  error: string | null;
  orchestrator: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  steps?: Step[];
}
export interface LogEntry { id: string; level: string; message: string; node_id?: string | null; data?: Json; created_at: string }
export interface Approval {
  id: string;
  execution_id: string;
  node_id: string;
  status: "pending" | "approved" | "rejected" | "expired" | string;
  title: string;
  details: Json;
  required_role: Role;
  decided_by?: string | null;
  comment?: string | null;
  expires_at?: string | null;
  created_at: string;
  decided_at?: string | null;
}
export interface Notification {
  id: string; execution_id: string; node_id: string; channel: string; recipient: string;
  subject: string; message: string; adapter: string; delivered: boolean; created_at: string;
}
export interface LlmCall {
  id: string; execution_id: string; node_id: string; provider: string; model: string; is_mock: boolean;
  latency_ms: number; input_tokens: number | null; output_tokens: number | null;
  estimated_cost_usd: number | null; created_at: string;
}
export interface Provider { provider: string; model: string; is_mock: boolean }
export interface Secret { id: string; name: string; allowed_hosts: string[]; created_at: string }

export interface JsonSchema {
  type?: string;
  title?: string;
  description?: string;
  enum?: string[];
  default?: Json;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  anyOf?: JsonSchema[];
  minimum?: number;
  maximum?: number;
  $ref?: string;
}
export type NodeTypes = Record<string, JsonSchema>;
