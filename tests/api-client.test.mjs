import test from "node:test";
import assert from "node:assert/strict";

import { createApiClient } from "../frontend/src/api-client.js";

function mockFetch(routes) {
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url, options });
    const route = routes.find((item) => item.url === url && item.method === (options.method || "GET"));
    if (!route) {
      return {
        ok: false,
        status: 404,
        text: async () => "not found"
      };
    }
    return {
      ok: route.ok ?? true,
      status: route.status ?? 200,
      json: async () => route.body,
      text: async () => route.text ?? JSON.stringify(route.body)
    };
  };
  fetchImpl.calls = calls;
  return fetchImpl;
}

test("api client calls Django health endpoint", async () => {
  const fetchImpl = mockFetch([
    { method: "GET", url: "http://127.0.0.1:5000/api/health", body: { ok: true } }
  ]);
  const api = createApiClient({ baseUrl: "http://127.0.0.1:5000", fetchImpl });

  const result = await api.health();

  assert.equal(result.ok, true);
  assert.equal(fetchImpl.calls[0].url, "http://127.0.0.1:5000/api/health");
});

test("api client sends documents to ingest endpoint", async () => {
  const fetchImpl = mockFetch([
    {
      method: "POST",
      url: "http://127.0.0.1:5000/api/ingest",
      body: { knowledgeBase: { stats: { documents: 1 } }, graph: { nodes: [], links: [] } }
    }
  ]);
  const api = createApiClient({ baseUrl: "http://127.0.0.1:5000/", fetchImpl });

  const result = await api.ingest([{ name: "a.md", text: "TCP 三次握手" }]);
  const body = JSON.parse(fetchImpl.calls[0].options.body);

  assert.equal(body.documents[0].name, "a.md");
  assert.equal(result.knowledgeBase.stats.documents, 1);
});

test("api client asks question and returns answer payload", async () => {
  const fetchImpl = mockFetch([
    {
      method: "POST",
      url: "http://127.0.0.1:5000/api/ask",
      body: { answer: { answer: "根据资料回答" }, graphPath: { nodeIds: ["n1"] }, exercises: [] }
    }
  ]);
  const api = createApiClient({ baseUrl: "http://127.0.0.1:5000", fetchImpl });

  const result = await api.ask("RAG 是什么？");
  const body = JSON.parse(fetchImpl.calls[0].options.body);

  assert.equal(body.question, "RAG 是什么？");
  assert.equal(result.graphPath.nodeIds[0], "n1");
});

test("api client grades targeted practice", async () => {
  const fetchImpl = mockFetch([
    {
      method: "POST",
      url: "http://127.0.0.1:5000/api/practice/grade",
      body: { score: 1, total: 3, nodeMastery: { n1: 0.2 } }
    }
  ]);
  const api = createApiClient({ baseUrl: "http://127.0.0.1:5000", fetchImpl });

  const result = await api.gradePractice([{ id: "q1" }], { q1: "answer" });

  assert.equal(result.nodeMastery.n1, 0.2);
});

test("api client reports backend errors with status", async () => {
  const fetchImpl = mockFetch([
    { method: "GET", url: "http://127.0.0.1:5000/api/health", ok: false, status: 500, text: "boom" }
  ]);
  const api = createApiClient({ baseUrl: "http://127.0.0.1:5000", fetchImpl });

  await assert.rejects(() => api.health(), /Django API 请求失败 500: boom/);
});

