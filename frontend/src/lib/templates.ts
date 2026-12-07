// The three Phase 1 demonstration workflows, imported from the backend sample files (no copies).
import customerEmail from "../../../app/samples/customer_email.json" with { type: "json" };
import invoiceReview from "../../../app/samples/invoice_review.json" with { type: "json" };
import leadProcessing from "../../../app/samples/lead_processing.json" with { type: "json" };
import type { Definition } from "../api/types.ts";
import { normalize } from "./graph.ts";

export interface Template {
  key: string;
  name: string;
  description: string;
  highlights: string[];
  definition: Definition;
  examplePayload: Record<string, unknown>;
}

function template(key: string, raw: unknown, highlights: string[]): Template {
  const s = raw as { name: string; description: string; definition: Partial<Definition>; example_payload: Record<string, unknown> };
  return {
    key,
    name: s.name,
    description: s.description,
    highlights,
    definition: normalize({ nodes: s.definition.nodes ?? [], edges: s.definition.edges ?? [], triggers: s.definition.triggers ?? [] }),
    examplePayload: s.example_payload,
  };
}

export const TEMPLATES: Template[] = [
  template("lead_processing", leadProcessing, ["Qualifies incoming leads with AI", "Routes them by condition", "Records follow-up notifications"]),
  template("customer_email", customerEmail, ["Classifies an incoming email", "Drafts a reply with AI", "Waits for human approval before sending"]),
  template("invoice_review", invoiceReview, ["Extracts invoice fields", "Flags missing or risky values", "Requests approval for flagged invoices"]),
];

export const examplePayloadFor = (workflowName: string) =>
  TEMPLATES.find((t) => workflowName.startsWith(t.name))?.examplePayload ?? {};
