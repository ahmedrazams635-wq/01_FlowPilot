import type {
  Approval, Definition, Execution, LlmCall, LogEntry, Me, NodeTypes, Notification, Provider,
  Secret, Workflow, WorkflowVersion, WorkflowWithSecret,
} from "./types.ts";

export class ApiError extends Error {
  status: number;
  code: string;
  details: string[];
  constructor(status: number, code: string, message: string, details: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface ClientOptions {
  baseUrl: string;
  getToken: () => string | null;
  onUnauthorized?: () => void;
  fetchImpl?: typeof fetch;
}

type Query = Record<string, string | number | undefined>;
export const PAGE_MAX = 200; // server-side upper bound of `limit`

export function createApi({ baseUrl, getToken, onUnauthorized, fetchImpl }: ClientOptions) {
  async function request<T>(
    method: string,
    path: string,
    options: { body?: unknown; query?: Query; headers?: Record<string, string>; anonymous?: boolean } = {},
  ): Promise<T> {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(options.query ?? {})) {
      if (value !== undefined && value !== "") params.set(key, String(value));
    }
    const query = params.toString();
    const headers: Record<string, string> = { ...options.headers };
    const token = options.anonymous ? null : getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    let response: Response;
    try {
      response = await (fetchImpl ?? fetch)(`${baseUrl}${path}${query ? `?${query}` : ""}`, {
        method,
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
    } catch {
      throw new ApiError(0, "network_error", `Cannot reach the API at ${baseUrl}. Check that the backend is running and that CORS_ORIGINS allows this page.`);
    }
    if (response.status === 204) return undefined as T;
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const error = (data as { error?: { code?: string; message?: string; details?: string[] } } | null)?.error;
      if (response.status === 401 && !options.anonymous) onUnauthorized?.();
      throw new ApiError(response.status, error?.code ?? "error", error?.message ?? `Request failed (${response.status})`, error?.details ?? []);
    }
    if (data === null) throw new ApiError(response.status, "bad_response", "The API returned a response that is not JSON");
    return data as T;
  }

  const id = encodeURIComponent;
  const listWorkflows = (limit = PAGE_MAX, offset = 0) =>
    request<Workflow[]>("GET", "/workflows", { query: { limit, offset } });

  return {
    login: (email: string, password: string) =>
      request<{ access_token: string; expires_in: number }>("POST", "/auth/login", { body: { email, password }, anonymous: true }),
    me: () => request<Me>("GET", "/auth/me"),

    nodeTypes: () => request<NodeTypes>("GET", "/node-types"),
    validate: (definition: Definition) =>
      request<{ valid: boolean; execution_order: string[] }>("POST", "/workflows/validate", { body: { definition } }),
    listWorkflows,
    /** The API returns no totals, so page until a short page. */
    async allWorkflows(): Promise<Workflow[]> {
      const all: Workflow[] = [];
      for (let offset = 0; ; offset += PAGE_MAX) {
        const page = await listWorkflows(PAGE_MAX, offset);
        all.push(...page);
        if (page.length < PAGE_MAX) return all;
      }
    },
    getWorkflow: (workflowId: string) => request<Workflow>("GET", `/workflows/${id(workflowId)}`),
    createWorkflow: (body: { name: string; description: string; definition: Definition }) =>
      request<WorkflowWithSecret>("POST", "/workflows", { body }),
    updateWorkflow: (workflowId: string, body: { name?: string; description?: string; definition?: Definition }) =>
      request<Workflow>("PATCH", `/workflows/${id(workflowId)}`, { body }),
    deleteWorkflow: (workflowId: string) => request<void>("DELETE", `/workflows/${id(workflowId)}`),
    versions: (workflowId: string) => request<WorkflowVersion[]>("GET", `/workflows/${id(workflowId)}/versions`),
    duplicateWorkflow: (workflowId: string) =>
      request<WorkflowWithSecret>("POST", `/workflows/${id(workflowId)}/duplicate`, { body: {} }),
    setActive: (workflowId: string, active: boolean) =>
      request<Workflow>("POST", `/workflows/${id(workflowId)}/${active ? "activate" : "deactivate"}`),
    rotateWebhookSecret: (workflowId: string) =>
      request<{ webhook_secret: string }>("POST", `/workflows/${id(workflowId)}/webhook-secret`),
    execute: (workflowId: string, payload: Record<string, unknown>, idempotencyKey?: string) =>
      request<Execution>("POST", `/workflows/${id(workflowId)}/execute`, {
        body: { payload },
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      }),

    listExecutions: (query: { workflow_id?: string; status?: string; limit?: number; offset?: number } = {}) =>
      request<Execution[]>("GET", "/executions", { query }),
    getExecution: (executionId: string) => request<Execution>("GET", `/executions/${id(executionId)}`),
    executionLogs: (executionId: string) => request<LogEntry[]>("GET", `/executions/${id(executionId)}/logs`),
    cancelExecution: (executionId: string) => request<Execution>("POST", `/executions/${id(executionId)}/cancel`),

    listApprovals: (status = "pending", limit = 50, offset = 0) =>
      request<Approval[]>("GET", "/approvals", { query: { status, limit, offset } }),
    decide: (approvalId: string, decision: "approved" | "rejected", comment: string) =>
      request<Approval>("POST", `/approvals/${id(approvalId)}/decision`, { body: { decision, comment } }),

    notifications: (executionId?: string, limit = 50) =>
      request<Notification[]>("GET", "/notifications", { query: { execution_id: executionId, limit } }),
    llmCalls: (executionId?: string, limit = 50) =>
      request<LlmCall[]>("GET", "/llm/calls", { query: { execution_id: executionId, limit } }),
    llmProvider: () => request<Provider>("GET", "/llm/provider"),

    listSecrets: () => request<Secret[]>("GET", "/secrets"),
    createSecret: (body: { name: string; value: string; allowed_hosts: string[] }) =>
      request<Secret>("POST", "/secrets", { body }),
    deleteSecret: (secretId: string) => request<void>("DELETE", `/secrets/${id(secretId)}`),
  };
}

export type Api = ReturnType<typeof createApi>;
