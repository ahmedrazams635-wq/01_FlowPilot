import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, createApi } from "../src/api/client.ts";

type Call = { url: string; init: RequestInit };
function setup(respond: (call: Call, n: number) => Response, token: string | null = "tok") {
  const calls: Call[] = [];
  let unauthorized = 0;
  const api = createApi({
    baseUrl: "http://api/api/v1", getToken: () => token, onUnauthorized: () => unauthorized++,
    fetchImpl: (async (url: string, init: RequestInit) => { calls.push({ url, init }); return respond({ url, init }, calls.length); }) as typeof fetch,
  });
  return { api, calls, unauthorized: () => unauthorized };
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

test("sends bearer token, query and body; login is anonymous", async () => {
  const { api, calls } = setup(() => json([]));
  await api.listExecutions({ status: "failed", workflow_id: "", limit: 5, offset: 0 });
  assert.equal(calls[0].url, "http://api/api/v1/executions?status=failed&limit=5&offset=0");
  assert.equal((calls[0].init.headers as Record<string, string>).Authorization, "Bearer tok");
  await api.login("a@b.co", "pw");
  assert.equal((calls[1].init.headers as Record<string, string>).Authorization, undefined);
  await api.execute("w1", { a: 1 }, "key-1");
  assert.equal(calls[2].init.body, '{"payload":{"a":1}}');
  assert.equal((calls[2].init.headers as Record<string, string>)["Idempotency-Key"], "key-1");
});

test("maps the backend error envelope and signals expired sessions", async () => {
  const s = setup(() => json({ error: { code: "unauthorized", message: "Token expired", details: [] } }, 401));
  await assert.rejects(s.api.me(), (e: ApiError) => e.status === 401 && e.message === "Token expired");
  assert.equal(s.unauthorized(), 1);
  await assert.rejects(s.api.login("a@b.co", "bad"));
  assert.equal(s.unauthorized(), 1, "a failed login is not an expired session");
});

test("handles 204 and network failures", async () => {
  const s = setup(() => new Response(null, { status: 204 }));
  assert.equal(await s.api.deleteWorkflow("w"), undefined);
  const offline = createApi({ baseUrl: "http://x", getToken: () => null, fetchImpl: (async () => { throw new TypeError("down"); }) as typeof fetch });
  await assert.rejects(offline.me(), (e: ApiError) => e.code === "network_error");
});

test("allWorkflows pages until a short page", async () => {
  const s = setup((_, n) => json(n === 1 ? Array.from({ length: 200 }, () => ({})) : [{}]));
  assert.equal((await s.api.allWorkflows()).length, 201);
  assert.match(s.calls[1].url, /offset=200/);
});
