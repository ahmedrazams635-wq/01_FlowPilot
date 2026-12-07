// Server-rendered component tests: real React, no browser needed.
import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { ApiError } from "../src/api/client.ts";
import type { Approval } from "../src/api/types.ts";
import { Badge, ErrorBox } from "../src/components/ui.tsx";
import { ProviderBadge } from "../src/components/Layout.tsx";
import { SchemaForm } from "../src/components/SchemaForm.tsx";
import { ApprovalCard } from "../src/pages/Approvals.tsx";

const approval: Approval = { id: "a", execution_id: "e1234567890", node_id: "approve", status: "pending", title: "Review invoice", details: { flags: ["Bank details changed"] }, required_role: "approver", created_at: "2026-01-15T12:00:00Z" };
const html = renderToStaticMarkup;

test("provider badge states clearly whether AI is mock", () => {
  assert.match(html(<ProviderBadge provider={{ provider: "mock", model: "m", is_mock: true }} />), /Mock AI/);
  assert.match(html(<ProviderBadge provider={{ provider: "anthropic", model: "x", is_mock: false }} />), /Live AI: anthropic/);
});

test("approval card offers decisions only to permitted roles", () => {
  assert.match(html(<ApprovalCard approval={approval} role="approver" onDecide={() => {}} />), />Approve</);
  assert.match(html(<ApprovalCard approval={approval} role="viewer" onDecide={() => {}} />), /cannot decide/);
  assert.doesNotMatch(html(<ApprovalCard approval={{ ...approval, status: "approved" }} role="admin" onDecide={() => {}} />), />Approve</);
  assert.match(html(<ApprovalCard approval={approval} role="admin" onDecide={() => {}} />), /Bank details changed/);
});

test("errors list server validation details and escape content", () => {
  const out = html(<ErrorBox error={new ApiError(422, "validation_failed", "Invalid <b>", ["node 'x': bad"])} />);
  assert.match(out, /role="alert"/);
  assert.match(out, /node &#x27;x&#x27;: bad/);
  assert.doesNotMatch(out, /<b>/);
  assert.match(html(<Badge status="awaiting_approval" />), /awaiting approval/);
});

test("node forms are generated from JSON schema", () => {
  const out = html(<SchemaForm schema={{ properties: { method: { type: "string", enum: ["GET", "POST"] }, url: { type: "string", title: "Url" } }, required: ["url"] }}
    config={{ url: "https://example.com" }} onChange={() => {}} onInvalid={() => {}} />);
  assert.match(out, /<option[^>]*>POST<\/option>/);
  assert.match(out, /value="https:\/\/example.com"/);
});
