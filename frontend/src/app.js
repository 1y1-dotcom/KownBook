import {
  answerQuestion,
  buildKnowledgeBase,
  DEFAULT_CHUNK_OPTIONS,
  estimateRagMetrics,
  extractKnowledgeGraph,
  generateQuiz,
  generateStudyPlan,
  generateTargetedExercises,
  getDefaultDocuments,
  gradeTargetedExercises,
  gradeQuiz,
  highlightKnowledgePath,
  normalizeChunkOptions,
  summarizeKnowledgeBase
} from "./app-core.js";
import { createApiClient } from "./api-client.js";

const state = {
  documents: [],
  kb: buildKnowledgeBase(getDefaultDocuments()),
  graph: null,
  graphPath: null,
  graphStats: null,
  graphNarrative: null,
  summary: null,
  quiz: [],
  targetExercises: [],
  nodeMastery: {},
  lastAnswer: null,
  apiMode: false,
  apiClient: createApiClient({ baseUrl: "http://127.0.0.1:5000" })
};
window.__debugState = state;

let graphChart = null;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function setActiveTab(tabId) {
  $$(".nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tabId);
  });
  $$(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === tabId);
  });
}

function syncStats() {
  $("#statDocs").textContent = state.kb.stats.documents;
  $("#statChunks").textContent = state.kb.stats.chunks;
  $("#statChars").textContent = state.kb.stats.characters.toLocaleString("zh-CN");
  $("#kbStatus").textContent = state.kb.stats.chunks ? "知识库已建立" : "等待资料";
  $("#kbStatus").classList.toggle("ready", state.kb.stats.chunks > 0);
  $("#apiStatus").textContent = state.apiMode ? "Django API" : "本地模拟";
  $("#apiStatus").classList.toggle("ready", state.apiMode);
}

function setApiMessage(message, type = "muted") {
  const messageEl = $("#apiMessage");
  messageEl.textContent = message;
  messageEl.className = type === "error" ? "api-error" : type === "ok" ? "api-ok" : "";
}

function refreshApiClient() {
  state.apiClient = createApiClient({ baseUrl: $("#apiBaseUrl").value.trim() || "http://127.0.0.1:5000" });
}

function selectedGraphMode() {
  return $("#graphMode")?.value || "auto";
}

function syncChunkControlValues() {
  const normalized = normalizeChunkOptions({
    chunkSize: $("#chunkSize").value,
    overlap: $("#overlap").value
  });
  $("#chunkSize").value = normalized.chunkSize;
  $("#overlap").value = normalized.overlap;
  $("#chunkSizeValue").textContent = normalized.chunkSize;
  $("#overlapValue").textContent = normalized.overlap;
  return normalized;
}

function renderPipeline(done = false) {
  const items = [
    ["解析资料", state.kb.stats.documents > 0],
    ["切分文本片段", state.kb.stats.chunks > 0],
    ["建立关键词向量索引", state.kb.stats.totalTerms > 0],
    ["生成问答、总结、出题能力", done]
  ];
  $("#pipelineList").innerHTML = items
    .map(([label, active]) => `<li class="${active ? "done" : ""}">${label}</li>`)
    .join("");
}

function renderDocuments() {
  $("#docList").innerHTML = state.kb.documents
    .map((doc) => `
      <article class="doc-item">
        <strong>${escapeHtml(doc.name)}</strong>
        <span>${doc.characters.toLocaleString("zh-CN")} 字 / 约 ${doc.estimatedPages} 页</span>
      </article>
    `)
    .join("");
}

function renderChunks() {
  $("#chunkPreview").innerHTML = state.kb.chunks
    .slice(0, 8)
    .map((chunk) => `
      <article class="chunk-card">
        <div><strong>${escapeHtml(chunk.source)}</strong><span>#${chunk.chunkIndex}</span></div>
        <p>${escapeHtml(chunk.text.slice(0, 150))}${chunk.text.length > 150 ? "..." : ""}</p>
      </article>
    `)
    .join("");
}

function getGraphNodeColor(node) {
  if (state.graphPath?.nodeIds?.includes(node.id)) return "#2f6fed";
  if (state.nodeMastery[node.id] !== undefined && state.nodeMastery[node.id] < 0.6) return "#d95f43";
  if (node.category === "RAG 流程") return "#0f8b8d";
  if (node.category === "课程概念") return "#7c5cff";
  if (node.category === "学习行为") return "#b98500";
  return "#667085";
}

function getGraphOption() {
  const graph = state.graph;
  const weakIds = new Set(Object.entries(state.nodeMastery)
    .filter(([, value]) => value < 0.6)
    .map(([id]) => id));
  const pathIds = new Set(state.graphPath?.nodeIds ?? []);
  const pathLinkIds = new Set(state.graphPath?.linkIds ?? []);

  return {
    tooltip: {
      formatter(params) {
        if (params.dataType === "node") {
          const mastery = state.nodeMastery[params.data.id];
          const masteryText = mastery === undefined ? "未测" : `${Math.round(mastery * 100)}%`;
          return `${params.data.name}<br/>类型：${params.data.category}<br/>掌握度：${masteryText}`;
        }
        return `${params.data.source} → ${params.data.target}<br/>${params.data.value}`;
      }
    },
    legend: [{ top: 8, data: graph.categories.map((item) => item.name) }],
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories: graph.categories,
        force: { repulsion: 180, edgeLength: 110 },
        label: { show: true, color: "#15202b", fontWeight: 700 },
        edgeLabel: { show: true, formatter: "{c}", color: "#667085", fontSize: 11 },
        data: graph.nodes.map((node) => ({
          ...node,
          itemStyle: {
            color: getGraphNodeColor(node),
            borderColor: weakIds.has(node.id) ? "#9d2c17" : pathIds.has(node.id) ? "#123f9b" : "#ffffff",
            borderWidth: weakIds.has(node.id) || pathIds.has(node.id) ? 3 : 1
          }
        })),
        links: graph.links.map((link) => ({
          ...link,
          lineStyle: {
            color: pathLinkIds.has(link.id) ? "#2f6fed" : "#b8c7d6",
            width: pathLinkIds.has(link.id) ? 4 : 1.4,
            curveness: 0.18
          }
        }))
      }
    ]
  };
}

function renderGraphJson() {
  $("#graphJson").textContent = JSON.stringify(
    {
      engine: state.graph.engine,
      nodes: state.graph.nodes.map(({ termFrequency, ...node }) => node),
      links: state.graph.links,
      highlightedPath: state.graphPath,
      weakNodes: Object.entries(state.nodeMastery)
        .filter(([, mastery]) => mastery < 0.6)
        .map(([nodeId, mastery]) => ({ nodeId, mastery }))
    },
    null,
    2
  );
}

function renderPathInsight() {
  const path = state.graphPath;
  const focused = state.graph.nodes.find((node) => node.id === path?.focusNodeId);
  const weakCount = Object.values(state.nodeMastery).filter((value) => value < 0.6).length;
  $("#pathInsight").innerHTML = `
    <div class="insight-row">
      <span>焦点节点</span>
      <strong>${escapeHtml(focused?.name ?? "等待提问")}</strong>
    </div>
    <div class="insight-row">
      <span>高亮路径</span>
      <strong>${path?.nodeIds?.length ?? 0} 个节点</strong>
    </div>
    <div class="insight-row">
      <span>薄弱节点</span>
      <strong>${weakCount} 个</strong>
    </div>
    <p>${escapeHtml(path?.explanation ?? "在资料问答区提问后，这里会展示相关知识路径。")}</p>
  `;
}

function renderGraph() {
  state.graph = state.graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
  state.graphPath = state.graphPath ?? highlightKnowledgePath(state.graph, state.lastAnswer, "RAG 为什么需要引用来源？");

  const chartEl = $("#graphChart");
  if (window.echarts && chartEl) {
    graphChart = graphChart || window.echarts.init(chartEl);
    graphChart.setOption(getGraphOption(), true);
  } else if (chartEl) {
    chartEl.innerHTML = `<div class="chart-fallback">ECharts 未加载，右侧仍可查看 JSON 图谱。</div>`;
  }

  renderGraphJson();
  renderPathInsight();
  renderTargetExercises();
}

function renderTargetExercises() {
  state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
  $("#targetPracticeForm").innerHTML = state.targetExercises
    .map((exercise, index) => `
      <article class="target-item">
        <div class="quiz-meta">
          <span>练习 ${index + 1}</span>
          <span>${escapeHtml(exercise.nodeName)}</span>
          <span>${escapeHtml(exercise.difficulty)}</span>
        </div>
        <label class="field">
          <span>${escapeHtml(exercise.question)}</span>
          <textarea name="${exercise.id}" rows="3" placeholder="根据高亮路径作答"></textarea>
        </label>
        <small>期望关键词：${exercise.expectedKeywords.map(escapeHtml).join("、")}</small>
      </article>
    `)
    .join("");
  $("#targetPracticeForm").insertAdjacentHTML("beforeend", `<button class="primary-button" type="submit">批改并标记薄弱节点</button>`);
}

function renderSummary() {
  const summary = state.summary || summarizeKnowledgeBase(state.kb);
  $("#summaryView").innerHTML = `
    <div class="summary-block">
      <h3>核心知识点</h3>
      <div class="keyword-row">${summary.keyPoints.map((term) => `<span>${escapeHtml(term)}</span>`).join("")}</div>
    </div>
    <div class="summary-block">
      <h3>资料主题</h3>
      <ul>${summary.themes.map((theme) => `<li>${escapeHtml(theme)}</li>`).join("")}</ul>
    </div>
    <div class="summary-block">
      <h3>可能考点</h3>
      <ul>${summary.examPoints.map((point) => `<li>${escapeHtml(point.prompt)}</li>`).join("")}</ul>
    </div>
  `;
}

function renderQuiz() {
  state.quiz = generateQuiz(state.kb, 5);
  $("#quizForm").innerHTML = state.quiz
    .map((item, index) => `
      <article class="quiz-item">
        <div class="quiz-meta">
          <span>Q${index + 1}</span>
          <span>${escapeHtml(item.difficulty)}</span>
          <span>${escapeHtml(item.type)}</span>
        </div>
        <label class="field">
          <span>${escapeHtml(item.question)}</span>
          <textarea name="${item.id}" rows="3" placeholder="输入你的答案"></textarea>
        </label>
        <details>
          <summary>查看参考答案</summary>
          <p>${escapeHtml(item.answer)}</p>
          <small>${escapeHtml(item.explanation)}</small>
        </details>
      </article>
    `)
    .join("");
  $("#quizForm").insertAdjacentHTML("beforeend", `<button class="primary-button" type="submit">提交批改</button>`);
}

function renderPlan() {
  const plan = generateStudyPlan(state.kb, {
    goal: $("#goalInput")?.value || "期末复习",
    days: $("#daysInput")?.value || 5,
    level: $("#levelInput")?.value || "基础一般"
  });

  $("#planView").innerHTML = plan
    .map((day) => `
      <article class="plan-card">
        <div class="plan-day">Day ${day.day}</div>
        <h3>${escapeHtml(day.title.replace(/^Day \d+: /, ""))}</h3>
        <p>${escapeHtml(day.focus)} / ${day.minutes} 分钟</p>
        <ul>${day.tasks.map((task) => `<li>${escapeHtml(task)}</li>`).join("")}</ul>
      </article>
    `)
    .join("");
}

function renderMetrics() {
  const question = $("#evalQuestion").value || "RAG 为什么需要引用来源？";
  const answer = answerQuestion(state.kb, question);
  const metrics = estimateRagMetrics(state.kb, question, answer);
  const rows = [
    ["上下文精确率", `${Math.round(metrics.contextPrecision * 100)}%`],
    ["引用忠实度", `${Math.round(metrics.citationFaithfulness * 100)}%`],
    ["检索片段", `${metrics.retrievedChunks} 个`],
    ["估算 Token", `${metrics.estimatedCostTokens}`],
    ["响应耗时", `${metrics.latencyMs} ms`]
  ];

  $("#metricsView").innerHTML = rows
    .map(([label, value]) => `
      <div class="metric">
        <span>${label}</span>
        <strong>${value}</strong>
      </div>
    `)
    .join("");
}

function addChat(role, text) {
  $("#chatLog").insertAdjacentHTML(
    "beforeend",
    `<article class="message ${role}"><span>${role === "user" ? "你" : "KnowBook"}</span><p>${escapeHtml(text)}</p></article>`
  );
  $("#chatLog").scrollTop = $("#chatLog").scrollHeight;
}

function renderCitations(result) {
  if (!result?.retrieved?.length) {
    $("#citationList").innerHTML = `<p class="empty">暂未检索到相关片段。</p>`;
    return;
  }

  $("#citationList").innerHTML = result.retrieved
    .map((chunk, index) => `
      <article class="citation-item">
        <div>
          <strong>Top ${index + 1} / ${escapeHtml(chunk.source)}</strong>
          <span>page ${chunk.page} · score ${chunk.score}</span>
        </div>
        <p>${escapeHtml(chunk.text)}</p>
        <small>命中词：${chunk.matchedTerms.map(escapeHtml).join("、") || "弱相关"}</small>
      </article>
    `)
    .join("");
}

function refreshAll() {
  syncStats();
  renderPipeline(true);
  renderDocuments();
  renderChunks();
  renderGraph();
  renderSummary();
  renderQuiz();
  renderPlan();
  renderMetrics();
}

function applyKnowledgePayload({ knowledgeBase, graph, graphStats, graphNarrative }) {
  state.kb = knowledgeBase;
  state.graph = graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
  state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, "RAG 为什么需要引用来源？");
  state.graphStats = graphStats || null;
  state.graphNarrative = graphNarrative || null;
  state.quiz = generateQuiz(state.kb, 5);
  state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
  state.summary = summarizeKnowledgeBase(state.kb);
  state.nodeMastery = {};
  state.lastAnswer = null;
}

async function rebuildKnowledgeBase(documents) {
  const { chunkSize, overlap } = syncChunkControlValues();
  state.documents = documents.length ? documents : getDefaultDocuments();

  if (state.apiMode) {
    try {
      console.log('[KnowBook] 正在发送 /api/ingest 请求...');
      refreshApiClient();
      const payload = await state.apiClient.ingest(state.documents, { chunkSize, overlap, graphMode: selectedGraphMode() });
      console.log('[KnowBook] /api/ingest 请求成功:', payload);
      applyKnowledgePayload(payload);
      setApiMessage("资料已发送到 Django 后端解析，前端正在使用 API 返回的知识库和图谱。", "ok");
    } catch (error) {
      console.error('[KnowBook] /api/ingest 请求失败:', error);
      setApiMessage(`Django API 暂时不可用：${error.message}`, "error");
      state.kb = buildKnowledgeBase(state.documents, { chunkSize, overlap });
      state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
      state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, "RAG 为什么需要引用来源？");
      state.quiz = generateQuiz(state.kb, 5);
      state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
      state.summary = summarizeKnowledgeBase(state.kb);
      state.nodeMastery = {};
      state.lastAnswer = null;
      setApiMessage(`Django API 不可用，已退回本地模拟：${error.message}`, "error");
    }
  } else {
    state.kb = buildKnowledgeBase(state.documents, { chunkSize, overlap });
    state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
    state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, "RAG 为什么需要引用来源？");
    state.quiz = generateQuiz(state.kb, 5);
    state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    state.summary = summarizeKnowledgeBase(state.kb);
    state.nodeMastery = {};
    state.lastAnswer = null;
  }
  refreshAll();
}

function readFiles(files) {
  return Promise.all(
    [...files].map((file) =>
      file.text().then((text) => ({
        name: file.name,
        text,
        format: /\.(md|markdown|mdx)$/i.test(file.name) ? "Markdown" : "Text",
        mimeType: /\.(md|markdown|mdx)$/i.test(file.name) ? "text/markdown" : "text/plain"
      }))
    )
  );
}

function bindEvents() {
  $$(".nav-button").forEach((button) => {
    button.addEventListener("click", () => setActiveTab(button.dataset.tab));
  });

  $("#loadSampleBtn").addEventListener("click", () => {
    $("#sourceText").value = "";
    rebuildKnowledgeBase(getDefaultDocuments());
    setActiveTab("workspace");
  });

  $("#clearBtn").addEventListener("click", () => {
    $("#sourceText").value = "";
    $("#fileInput").value = "";
    rebuildKnowledgeBase([]);
  });

  $("#chunkSize").addEventListener("input", (event) => {
    event.target.value = normalizeChunkOptions({
      chunkSize: event.target.value,
      overlap: $("#overlap").value
    }).chunkSize;
    syncChunkControlValues();
  });

  $("#overlap").addEventListener("input", (event) => {
    event.target.value = normalizeChunkOptions({
      chunkSize: $("#chunkSize").value,
      overlap: event.target.value
    }).overlap;
    syncChunkControlValues();
  });

  $("#buildKbBtn").addEventListener("click", async () => {
    console.log('[KnowBook] 建立知识库按钮被点击');
    const pasted = $("#sourceText").value.trim();
    const uploaded = $("#fileInput").files.length ? await readFiles($("#fileInput").files) : [];
    const documents = [
      ...uploaded,
      ...(pasted ? [{ name: "粘贴资料.md", text: pasted }] : [])
    ];
    rebuildKnowledgeBase(documents);
  });

  $("#apiModeToggle").addEventListener("change", async (event) => {
    console.log('[KnowBook] API 模式切换:', event.target.checked);
    state.apiMode = event.target.checked;
    refreshApiClient();
    syncStats();
    if (!state.apiMode) {
      setApiMessage("已切回本地模拟模式。", "muted");
      return;
    }
    try {
      console.log('[KnowBook] 正在发送 /api/health 请求 (toggle)...');
      const health = await state.apiClient.health();
      console.log('[KnowBook] /api/health 请求成功 (toggle):', health);
      setApiMessage(`Django 后端可用：${health.engine ?? "API online"}`, "ok");
    } catch (error) {
      console.error('[KnowBook] /api/health 请求失败 (toggle):', error);
      syncStats();
      setApiMessage(`Django 后端连接失败：${error.message}`, "error");
    }
  });

  $("#checkApiBtn").addEventListener("click", async () => {
    console.log('[KnowBook] 检测后端按钮被点击');
    refreshApiClient();
    try {
      console.log('[KnowBook] 正在发送 /api/health 请求...');
      const health = await state.apiClient.health();
      console.log('[KnowBook] /api/health 请求成功:', health);
      setApiMessage(`Django 后端可用：${health.engine ?? "API online"}`, "ok");
    } catch (error) {
      console.error('[KnowBook] /api/health 请求失败:', error);
      setApiMessage(`Django 后端连接失败：${error.message}`, "error");
    }
  });

  $("#questionForm").addEventListener("submit", async (event) => {
    console.log('[KnowBook] 问答提交');
    event.preventDefault();
    const question = $("#questionInput").value.trim();
    if (!question) return;
    addChat("user", question);

    let result;
    if (state.apiMode) {
      try {
        refreshApiClient();
        console.log('[KnowBook] 正在发送 /api/ask 请求...');
        const payload = await state.apiClient.ask(question);
        console.log('[KnowBook] /api/ask 请求成功:', payload);
        result = payload.answer;
        state.graphPath = payload.graphPath ?? highlightKnowledgePath(state.graph, result, question);
        state.targetExercises = payload.exercises ?? generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
        setApiMessage("本次问答来自 Django API。", "ok");
      } catch (error) {
        console.error('[KnowBook] /api/ask 请求失败:', error);
        syncStats();
        result = answerQuestion(state.kb, question);
        setApiMessage(`Django API 问答失败，已退回本地模拟：${error.message}`, "error");
      }
    } else {
      result = answerQuestion(state.kb, question);
      state.graphPath = highlightKnowledgePath(state.graph, result, question);
      state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    }

    state.lastAnswer = result;
    state.graph = state.graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
    state.graphPath = state.graphPath ?? highlightKnowledgePath(state.graph, result, question);
    addChat("assistant", result.answer);
    renderCitations(result);
    renderGraph();
    renderMetrics();
    $("#questionInput").value = "";
  });

  $("#graphBtn").addEventListener("click", () => {
    state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
    state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, $("#questionInput").value || "RAG 为什么需要引用来源？");
    state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    state.summary = summarizeKnowledgeBase(state.kb);
    renderGraph();
  });

  $("#jsonBtn").addEventListener("click", () => {
    $("#graphJson").classList.toggle("visible");
  });

  $("#summaryBtn").addEventListener("click", () => {
    state.summary = summarizeKnowledgeBase(state.kb);
    renderSummary();
  });

  $("#quizBtn").addEventListener("click", () => {
    state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    renderQuiz();
    $("#quizResult").innerHTML = "";
  });

  $("#quizForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answers = Object.fromEntries(form.entries());
    const result = gradeQuiz(state.quiz, answers);
    $("#quizResult").innerHTML = `
      <strong>得分：${result.score} / ${result.total}</strong>
      <ul>${result.feedback.map((item, index) => `<li>Q${index + 1}: ${escapeHtml(item.comment)}</li>`).join("")}</ul>
    `;
  });

  $("#planBtn").addEventListener("click", renderPlan);
  $("#evalBtn").addEventListener("click", renderMetrics);

  $("#targetPracticeForm").addEventListener("submit", async (event) => {
    console.log('[KnowBook] 针对性练习提交');
    event.preventDefault();
    const answers = Object.fromEntries(new FormData(event.currentTarget).entries());
    let result;
    if (state.apiMode) {
      try {
        refreshApiClient();
        console.log('[KnowBook] 正在发送 /api/practice/grade 请求...');
        result = await state.apiClient.gradePractice(state.targetExercises, answers);
        console.log('[KnowBook] /api/practice/grade 请求成功:', result);
        setApiMessage("练习批改来自 Django API。", "ok");
      } catch (error) {
        console.error('[KnowBook] /api/practice/grade 请求失败:', error);
        syncStats();
        result = gradeTargetedExercises(state.targetExercises, answers);
        setApiMessage(`Django API 批改失败，已退回本地模拟：${error.message}`, "error");
      }
    } else {
      result = gradeTargetedExercises(state.targetExercises, answers);
    }
    state.nodeMastery = { ...state.nodeMastery, ...result.nodeMastery };
    $("#targetPracticeResult").innerHTML = `
      <strong>针对性练习得分：${result.score} / ${result.total}</strong>
      <ul>${result.feedback.map((item) => `<li>${escapeHtml(item.nodeName)}：${escapeHtml(item.comment)}</li>`).join("")}</ul>
    `;
    renderGraph();
  });

  window.addEventListener("resize", () => {
    graphChart?.resize();
  });
}

state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
state.graphPath = highlightKnowledgePath(state.graph, null, "RAG 为什么需要引用来源？");
$("#chunkSize").value = DEFAULT_CHUNK_OPTIONS.chunkSize;
$("#overlap").value = DEFAULT_CHUNK_OPTIONS.overlap;
syncChunkControlValues();
bindEvents();
refreshAll();
addChat("assistant", "示例知识库已载入。你可以直接提问，也可以在工作台上传或粘贴自己的资料。");
renderCitations({ retrieved: state.kb.chunks.slice(0, 3).map((chunk) => ({ ...chunk, score: 0, matchedTerms: [] })) });

