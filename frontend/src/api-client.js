export function createApiClient({ baseUrl = "http://127.0.0.1:5000", fetchImpl = fetch } = {}) {
  const root = String(baseUrl).replace(/\/+$/, "");

  async function request(path, options = {}) {
    const response = await fetchImpl(`${root}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers ?? {})
      },
      ...options
    });

    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        const body = await response.text();
        try {
          const parsed = JSON.parse(body);
          message = parsed.error || parsed.message || message;
        } catch (_) {
          message = `${response.status}: ${body.slice(0, 100)}`;
        }
      } catch (_) {
      }
      throw new Error(`Django API 请求失败 ${message}`);
    }

    return response.json();
  }

  return {
    health() {
      return request("/api/health");
    },
    ingest(documents, options = {}) {
      return request("/api/ingest", {
        method: "POST",
        body: JSON.stringify({
          documents,
          ...(options.chunkSize !== undefined ? { chunkSize: options.chunkSize } : {}),
          ...(options.overlap !== undefined ? { overlap: options.overlap } : {}),
          ...(options.graphMode !== undefined ? { graphMode: options.graphMode } : {})
        })
      });
    },
    graph() {
      return request("/api/graph");
    },
    summary() {
      return request("/api/summary");
    },
    keywords() {
      return request("/api/keywords");
    },
    qa() {
      return request("/api/qa");
    },
    explainGraphNode(nodeId) {
      return request("/api/graph/explain", {
        method: "POST",
        body: JSON.stringify({ nodeId })
      });
    },
    ask(question) {
      return request("/api/ask", {
        method: "POST",
        body: JSON.stringify({ question })
      });
    },
    generatePractice(count = 5) {
      return request("/api/practice/generate", {
        method: "POST",
        body: JSON.stringify({ count })
      });
    },
    gradePractice(exercises, answers) {
      return request("/api/practice/grade", {
        method: "POST",
        body: JSON.stringify({ exercises, answers })
      });
    }
  };
}

