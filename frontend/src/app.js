import {
  answerQuestion,
  buildKnowledgeBase,
  buildSummaryFromDocuments,
  createTimer,
  documentFormat,
  documentMime,
  enhanceMathRendering,
  escapeHtml,
  estimateRagMetrics,
  extractKnowledgeGraph,
  generateQuiz,
  generateStudyPlan,
  generateTargetedExercises,
  getDefaultDocuments,
  gradeTargetedExercises,
  gradeQuiz,
  highlightKnowledgePath,
  inferCoreConcepts,
  localCitationsFromDocuments,
  relevantSnippets,
  renderInlineMarkdown,
  renderMarkdown,
  sentenceSnippets,
  setMarkdownContent,
  summarizeKnowledgeBase,
  withLearningRoute
} from "./app-core.js";
import { createApiClient } from "./api-client.js";

const DEFAULT_EVAL_QUESTION = "RAG 为什么需要引用来源？";

const state = {
  documents: [],
  kb: buildKnowledgeBase(getDefaultDocuments()),
  graph: null,
  graphPath: null,
  summary: null,
  summaryMd: null,
  aiStatus: null,
  ragflow: null,
  quiz: [],
  targetExercises: [],
  nodeMastery: {},
  lastAnswer: null,
  apiMode: false,
  apiClient: createApiClient({ baseUrl: "" }),
  loading: { kbBuilding: false, chatAnswering: false },
  timings: {}
};
window.__debugState = state;

let graphChart = null;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

function setActiveTab(tabId) {
  $$(".nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tabId);
  });
  $$(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === tabId);
  });
  if (tabId === "graph" && graphChart) {
    setTimeout(function() { graphChart.resize(); }, 50);
  }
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
  var url = ($("#apiBaseUrl").value || "").trim();
  // 空字符串会让 JS 默认参数失效，必须显式传 undefined 才能命中默认值
  state.apiClient = createApiClient({ baseUrl: url || undefined });
}

function selectedGraphMode() {
  return $("#graphMode")?.value || "auto";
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
  const grid = document.getElementById("chunkPreview");
  if (!grid) return;
  grid.innerHTML = "";
  const chunks = state.kb.chunks.slice(0, 16);
  if (!chunks.length) {
    grid.innerHTML = '<p style="color:var(--text-hint);font-size:13px;grid-column:1/-1">暂无文本片段。</p>';
    return;
  }

  function renderBatch(start) {
    const end = Math.min(start + 4, chunks.length);
    const frag = document.createDocumentFragment();
    for (let i = start; i < end; i++) {
      const chunk = chunks[i];
      const concepts = chunk.concepts?.length ? chunk.concepts : inferCoreConcepts(chunk.text, 6);
      const isLong = chunk.text.length > 150;
      const textPreview = chunk.text.slice(0, 150);
      const card = document.createElement("article");
      card.className = "chunk-item";
      card.innerHTML = '<div class="chunk-meta">'
        + '<span>#' + chunk.chunkIndex + '</span>'
        + '<span>' + escapeHtml(chunk.source || "资料") + '</span>'
        + '<span>' + chunk.text.length + ' 字</span>'
        + '<span>p.' + (chunk.page || 1) + '</span>'
        + (chunk.score !== undefined ? '<span>score ' + chunk.score + '</span>' : '')
        + '</div>'
        + '<div style="font-size:12px;color:var(--lavender-deep);font-weight:800;margin-bottom:6px">核心标签：' + (concepts.map(function(t) { return escapeHtml(t); }).join("、") || "暂无概念标签") + '</div>'
        + '<div>' + escapeHtml(textPreview) + (isLong ? "..." : "") + '</div>'
        + (isLong ? '<button class="chunk-toggle-btn">展开全文</button>' : '')
        + '<div class="chunk-metadata-expanded">'
        + '<strong>完整内容：</strong><br>' + escapeHtml(chunk.text)
        + (concepts.length ? '<div style="margin-top:6px"><strong>核心标签：</strong>' + concepts.map(function(t) { return escapeHtml(t); }).join("、") + '</div>' : '')
        + (chunk.tokens ? '<div style="margin-top:6px"><strong>关键词：</strong>' + chunk.tokens.slice(0, 10).map(function(t) { return escapeHtml(t); }).join(", ") + '</div>' : '')
        + (chunk.matchedTerms ? '<div style="margin-top:4px"><strong>命中词：</strong>' + chunk.matchedTerms.map(function(t) { return escapeHtml(t); }).join(", ") + '</div>' : '')
        + '</div>';
      // Toggle expand
      var toggleBtn = card.querySelector(".chunk-toggle-btn");
      if (toggleBtn) {
        toggleBtn.addEventListener("click", function() {
          var isExpanded = card.classList.toggle("expanded");
          toggleBtn.textContent = isExpanded ? "收起" : "展开全文";
        });
      }
      frag.appendChild(card);
    }
    grid.appendChild(frag);
    if (end < chunks.length) {
      requestAnimationFrame(function() { renderBatch(end); });
    } else {
      grid.insertAdjacentHTML("beforeend",
        '<div style="grid-column:1/-1;text-align:center;font-size:12px;color:var(--text-muted);padding:8px">共 ' + state.kb.chunks.length + ' 个片段</div>'
      );
    }
  }
  requestAnimationFrame(function() { renderBatch(0); });
}

function getGraphNodeColor(node) {
  if (state.graphPath?.nodeIds?.includes(node.id)) return "#2f6fed";
  if (state.nodeMastery[node.id] !== undefined && state.nodeMastery[node.id] < 0.6) return "#d95f43";
  if (node.category === "RAG 流程") return "#5DDEC9";
  if (node.category === "课程概念") return "#7C5CFF";
  if (node.category === "学习行为") return "#FFCC5C";
  if (node.category === "技术要点") return "#67E8F9";
  if (node.category === "核心概念") return "#FF6BA8";
  return "#B08AE8";
}

function renderGraphData() {
  state.graph = state.graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
  state.graph = withLearningRoute(state.graph, state.kb);
  state.graphPath = state.graphPath ?? highlightKnowledgePath(state.graph, state.lastAnswer, DEFAULT_EVAL_QUESTION);

  const graphData = state.graph;
  const weakIds = new Set(Object.entries(state.nodeMastery)
    .filter(function([, v]) { return v < 0.6; })
    .map(function([id]) { return id; }));
  const pathIds = new Set(state.graphPath?.nodeIds ?? []);
  const pathLinkIds = new Set(state.graphPath?.linkIds ?? []);

  var relColors = { "frequent_cooccur": "#FF6BA8", "cooccur": "#B08AE8", "same_category": "#5DDEC9", "leads_to": "#2f6fed", "depends_on": "#FFCC5C", "related": "#9B7EB8", "替代方案": "#d95f43", "实现方式": "#20815a" };

  const chartEl = document.getElementById("graphChart");
  if (window.echarts && chartEl) {
    graphChart = graphChart || window.echarts.init(chartEl);
    graphChart.setOption({
      backgroundColor: "transparent",
      animation: true,
      animationDuration: 1000,
      animationEasing: "elasticOut",
      animationDelay: function(idx) { return idx * 60; },
      series: [{
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories: graphData.categories || [],
        force: { repulsion: 320, edgeLength: [130, 280], layoutAnimation: true, friction: 0.08, gravity: 0.06 },
        label: { show: true, color: "#2A1245", fontWeight: 700, fontSize: 12, fontFamily: "Nunito, Noto Sans SC, sans-serif", overflow: "truncate", width: 80 },
        edgeLabel: {
          show: true,
          formatter: function(p) { return p.data.label || p.data.value || ""; },
          fontSize: 10,
          color: "#7C4DCA",
          fontWeight: 600,
          backgroundColor: "rgba(255,255,255,0.85)",
          padding: [2, 4],
          borderRadius: 4
        },
        lineStyle: { color: "#b8c7d6", opacity: 0.6, curveness: 0.25, width: 1.5 },
        emphasis: { focus: "adjacency", lineStyle: { width: 3 }, itemStyle: { shadowBlur: 20, shadowColor: "rgba(176,138,232,0.5)" } },
        edgeSymbol: ["none", "arrow"],
        edgeSymbolSize: [0, 6],
        data: graphData.nodes.map(function(node) {
          return {
            id: node.id,
            name: node.name,
            category: node.category || node.type || "核心概念",
            symbolSize: node.symbolSize || 40,
            value: node.value || node.importance || 1,
            summary: node.summary || "",
            keywords: node.keywords || [],
            sourceChunkIds: node.sourceChunkIds || [],
            importance: node.importance || 0.5,
            itemStyle: {
              color: getGraphNodeColor(node),
              borderColor: weakIds.has(node.id) ? "#9d2c17" : pathIds.has(node.id) ? "#123f9b" : "#ffffff",
              borderWidth: weakIds.has(node.id) || pathIds.has(node.id) ? 3 : 1.5,
              shadowBlur: 8,
              shadowColor: "rgba(176,138,232,0.2)"
            }
          };
        }),
        links: graphData.links.map(function(link) {
          var isPath = pathLinkIds.has(link.id);
          var relColor = relColors[link.type] || relColors[link.label] || (isPath ? "#2f6fed" : "#b8c7d6");
          return {
            id: link.id,
            source: link.source,
            target: link.target,
            label: link.label || link.value || link.type || "",
            value: link.label || link.value || "",
            lineStyle: {
              color: relColor,
              width: isPath ? 4 : (link.weight || 1) * 1.6,
              curveness: 0.2,
              opacity: isPath ? 0.9 : 0.6
            }
          };
        })
      }],
      tooltip: {
        trigger: "item",
        confine: true,
        formatter: function(params) {
          if (params.dataType === "node") {
            var m = state.nodeMastery[params.data.id];
            var masteryText = m !== undefined ? Math.round(m * 100) + "%" : "未测";
            var summary = params.data.summary || "";
            if (summary.length > 120) summary = summary.slice(0, 117) + "...";
            return "<div style=\"max-width:280px\"><strong style=\"font-size:14px;color:#2A1245\">" +
              (params.data.name || "") + "</strong><br/>" +
              "<span style=\"font-size:11px;color:#9B7EB8\">类别：" + (params.data.category || "知识点") +
              " · 掌握度：" + masteryText + "</span>" +
              (summary ? "<br/><span style=\"font-size:12px;color:#4A3060\">" + summary + "</span>" : "") +
              "</div>";
          }
          return "<span style=\"font-size:12px\"><strong>" + (params.data.source || "") + "</strong> → <strong>" +
            (params.data.target || "") + "</strong><br/>关系：" + (params.data.label || params.data.value || "相关") + "</span>";
        }
      },
      legend: [{
        top: 8,
        left: "center",
        data: (graphData.categories || []).map(function(item) { return item.name; }),
        textStyle: { fontSize: 11, color: "#4A3060" }
      }]
    }, true);

    graphChart.off("click");
    graphChart.on("click", function(params) {
      if (params.dataType === "node") explainGraphNode(params.data);
    });
  } else if (chartEl) {
    chartEl.innerHTML = '<div class="chart-fallback">ECharts 未加载，右侧仍可查看 JSON 图谱。</div>';
  }

  renderGraphJson();
  renderPathInsight();
  renderLearningRoute(graphData);
  renderTargetExercises();
}

function renderGraph() {
  renderGraphData();
}

function findGraphNodeById(nodeId) {
  return (state.graph?.nodes || []).find(function(node) { return node.id === nodeId; });
}

function getRoadmapEntry(nodeId, graphData = state.graph) {
  return (graphData?.roadmap?.nodes || []).find(function(item) { return item.nodeId === nodeId; }) || {
    nodeId,
    prerequisiteNodeIds: [],
    directPrerequisiteNodeIds: [],
    nextNodeId: null
  };
}

function compactGraphNode(node) {
  if (!node) return null;
  return {
    id: node.id,
    name: node.name,
    type: node.type || "",
    category: node.category || "",
    summary: node.summary || ""
  };
}

function orderedRoadmapNodeIds(graphData) {
  var entries = graphData?.roadmap?.nodes || [];
  var entryMap = Object.fromEntries(entries.map(function(entry) { return [entry.nodeId, entry]; }));
  var ordered = [];
  var seen = new Set();
  var current = graphData?.roadmap?.sourceNodeId;
  while (current && entryMap[current] && !seen.has(current)) {
    ordered.push(current);
    seen.add(current);
    current = entryMap[current].nextNodeId;
  }
  (graphData.learningRoute || []).forEach(function(step) {
    if (step.nodeId && !seen.has(step.nodeId)) {
      ordered.push(step.nodeId);
      seen.add(step.nodeId);
    }
  });
  entries.forEach(function(entry) {
    if (entry.nodeId && !seen.has(entry.nodeId)) {
      ordered.push(entry.nodeId);
      seen.add(entry.nodeId);
    }
  });
  (graphData.nodes || []).forEach(function(node) {
    if (node.id && !seen.has(node.id)) ordered.push(node.id);
  });
  return ordered;
}

function localNodeExplanation(node) {
  var entry = getRoadmapEntry(node.id);
  var prerequisiteNodes = (entry.prerequisiteNodeIds || [])
    .map(findGraphNodeById)
    .filter(Boolean)
    .map(compactGraphNode);
  var directPrerequisiteNodes = (entry.directPrerequisiteNodeIds || [])
    .map(findGraphNodeById)
    .filter(Boolean)
    .map(compactGraphNode);
  var recommendedNextNode = compactGraphNode(findGraphNodeById(entry.nextNodeId));
  var learningPath = prerequisiteNodes.map(function(item) { return item.name; }).concat([node.name]);
  if (recommendedNextNode?.name) learningPath.push(recommendedNextNode.name);
  return {
    nodeId: node.id,
    title: node.name,
    explanation: node.summary || node.name + " 是当前资料中的知识点。",
    knowledgeBaseGrounding: node.summary || "本地模式使用前端规则提取的节点信息。",
    modelExpansion: "开启 Django API 后会调用大模型补充推导、例子和延伸知识。",
    learningPath,
    prerequisiteNodes,
    directPrerequisiteNodes,
    recommendedNextNode,
    examples: [],
    pitfalls: ["只看节点名称，没有结合原文片段理解。"],
    relatedConcepts: (state.graph.nodes || [])
      .filter(function(n) { return n.id !== node.id; })
      .slice(0, 4)
      .map(function(n) { return n.name; }),
    commonMistakes: ["只看节点名称，没有结合原文片段理解。"],
    suggestedQuestions: [node.name + " 和哪些概念有关？"],
    citations: []
  };
}

function renderLearningRoute(graphData) {
  var container = document.getElementById("learningRouteView");
  if (!container) return;
  var orderedIds = orderedRoadmapNodeIds(graphData);
  if (!orderedIds.length) {
    container.innerHTML = '<div class="route-empty">尚无学习路线。刷新图谱或上传更多资料。</div>';
    return;
  }
  var routeByNodeId = Object.fromEntries((graphData.learningRoute || []).map(function(step) { return [step.nodeId, step]; }));
  var nodeById = Object.fromEntries((graphData.nodes || []).map(function(node) { return [node.id, node]; }));
  var html = '<div class="route-visualization">';
  orderedIds.forEach(function(nodeId, index) {
    var node = nodeById[nodeId] || {};
    var step = routeByNodeId[nodeId] || {};
    var entry = getRoadmapEntry(nodeId, graphData);
    var nextNode = nodeById[entry.nextNodeId];
    var prerequisiteCount = (entry.prerequisiteNodeIds || []).length;
    html += '<div class="route-viz-step active" data-node-id="' + escapeHtml(nodeId) + '">'
      + '<div class="viz-content">'
      + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">'
      + '<strong style="font-size:15px;color:var(--text-head)">' + escapeHtml(step.title || node.name || nodeId) + '</strong>'
      + '<span class="route-step-badge">' + (nodeId === graphData.roadmap?.sourceNodeId ? "源头" : "Step " + (step.stage || index + 1)) + '</span></div>'
      + '<p style="font-size:13px;color:var(--text-muted);margin-top:6px">' + escapeHtml(step.whyLearnNow || node.summary || "点击查看这个知识点的前置知识和推荐下一步。") + '</p>'
      + '<div class="route-roadmap-meta"><span>前置 ' + prerequisiteCount + ' 个</span><span>下一步：' + escapeHtml(nextNode?.name || "暂无推荐后置") + '</span></div>'
      + (step.branchOptions && step.branchOptions.length ? '<div class="route-branch-chips">' + step.branchOptions.map(function(b) { return '<button class="route-branch-button" data-node-id="' + escapeHtml(b.nodeId) + '">' + escapeHtml(b.title) + '</button>'; }).join("") + '</div>' : "")
      + (step.recommendedQuestions && step.recommendedQuestions.length ? '<div style="margin-top:8px;font-size:11px;color:var(--text-hint)">' + step.recommendedQuestions.map(function(q) { return '<span style="font-size:12px;color:var(--lavender-deep);background:var(--lavender-light);padding:2px 8px;border-radius:8px;margin-right:4px;display:inline-block">' + escapeHtml(q) + '</span>'; }).join("") + '</div>' : "")
      + '</div></div>';
  });
  html += '</div>';
  if (graphData.progressionSummary) {
    html += '<div class="path-insight" style="margin-top:12px">' + escapeHtml(graphData.progressionSummary) + '</div>';
  }
  container.innerHTML = html;

  container.querySelectorAll(".route-branch-button").forEach(function(btn) {
    btn.addEventListener("click", function(e) { e.stopPropagation(); var node = findGraphNodeById(btn.dataset.nodeId); if (node) explainGraphNode(node); });
  });
  container.querySelectorAll(".route-viz-step").forEach(function(el) {
    el.addEventListener("click", function() { var node = findGraphNodeById(el.dataset.nodeId); if (node) explainGraphNode(node); });
  });
}

async function explainGraphNode(node) {
  var fullNode = findGraphNodeById(node?.id) || node;
  if (!fullNode) return;
  var panel = document.getElementById("graphExplanation");
  if (!panel) return;
  panel.innerHTML = '<h3>' + escapeHtml(fullNode.name) + '</h3><p style="color:var(--text-muted)">正在生成讲解…</p>';

  if (state.apiMode) {
    try {
      refreshApiClient();
      var data = await state.apiClient.explainGraphNode(fullNode.id);
      renderNodeExplanation(data);
      return;
    } catch (error) {
      setApiMessage("图谱节点讲解失败：" + error.message, "error");
    }
  }
  renderNodeExplanation(localNodeExplanation(fullNode));
}

function renderNodeExplanation(data) {
  var panel = document.getElementById("graphExplanation");
  if (!panel) return;
  var d = data || {};
  var renderRoadmapNode = function(item) {
    var node = typeof item === "string" ? { name: item } : (item || {});
    if (node.id) {
      return '<li><button type="button" class="node-link-button" data-node-id="' + escapeHtml(node.id) + '">' + escapeHtml(node.name || node.id) + '</button></li>';
    }
    return '<li>' + escapeHtml(node.name || "未知节点") + '</li>';
  };
  var prerequisiteNodes = d.prerequisiteNodes || [];
  var directPrerequisiteNodes = d.directPrerequisiteNodes || [];
  var nextNode = d.recommendedNextNode;
  var nextHtml = nextNode && (nextNode.id || nextNode.name)
    ? '<button type="button" class="node-link-button recommended" data-node-id="' + escapeHtml(nextNode.id || "") + '">' + escapeHtml(nextNode.name || nextNode.id || "推荐后置") + '</button>'
    : '<span class="route-next-empty">暂无推荐后置</span>';
  panel.innerHTML = '<h3>' + escapeHtml(d.title || "知识点讲解") + '</h3>'
    + '<p>' + escapeHtml(d.explanation || "") + '</p>'
    + '<p><strong>前置知识</strong></p><ul class="node-roadmap-list">' + (prerequisiteNodes.length ? prerequisiteNodes.map(renderRoadmapNode).join("") : '<li>暂无前置知识</li>') + '</ul>'
    + '<p><strong>直接前置</strong></p><ul class="node-roadmap-list">' + (directPrerequisiteNodes.length ? directPrerequisiteNodes.map(renderRoadmapNode).join("") : '<li>暂无直接前置</li>') + '</ul>'
    + '<p><strong>推荐后置</strong></p><div class="node-next-target">' + nextHtml + '</div>'
    + '<p><strong>资料依据</strong></p><p>' + escapeHtml(d.knowledgeBaseGrounding || "暂无") + '</p>'
    + '<p><strong>模型补充</strong></p><p>' + escapeHtml(d.modelExpansion || "暂无") + '</p>'
    + '<p><strong>学习路径</strong></p><ul>' + (d.learningPath || []).map(function(item) { return '<li>' + escapeHtml(item) + '</li>'; }).join("") + '</ul>'
    + '<p><strong>易错点</strong></p><ul>' + (d.pitfalls || d.commonMistakes || []).map(function(item) { return '<li>' + escapeHtml(item) + '</li>'; }).join("") + '</ul>'
    + '<p><strong>相关概念</strong></p><ul>' + (d.relatedConcepts || []).map(function(item) { return '<li>' + escapeHtml(item) + '</li>'; }).join("") + '</ul>'
    + '<p><strong>建议追问</strong></p><ul>' + (d.suggestedQuestions || []).map(function(item) { return '<li>' + escapeHtml(item) + '</li>'; }).join("") + '</ul>'
    + '<p><strong>引用线索</strong></p><ul>' + (d.citations || []).map(function(item) { return '<li>' + escapeHtml(item.source || "资料") + ' · chunk ' + (item.chunkIndex || 1) + (item.quote ? "：" + escapeHtml(item.quote) : "") + '</li>'; }).join("") + '</ul>';
  panel.querySelectorAll(".node-link-button").forEach(function(btn) {
    btn.addEventListener("click", function() {
      var node = findGraphNodeById(btn.dataset.nodeId);
      if (node) explainGraphNode(node);
    });
  });
}

function renderGraphJson() {
  $("#graphJson").textContent = JSON.stringify(
    {
      engine: state.graph.engine,
      nodes: state.graph.nodes.map(({ termFrequency, ...node }) => node),
      links: state.graph.links,
      roadmap: state.graph.roadmap,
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

function renderTargetExercises(options = {}) {
  if (options.regenerate || !state.targetExercises.length) {
    state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
  }
  var form = document.getElementById("targetPracticeForm");
  if (!form) return;

  if (!state.targetExercises.length) {
    form.innerHTML = '<p style="color:var(--text-muted);font-size:13px;padding:12px">当前知识图谱暂无可生成的针对性练习。请在「资料问答」中提问后再试。</p>';
    var resultBox = document.getElementById("targetPracticeResult");
    if (resultBox) resultBox.innerHTML = "";
    return;
  }

  var html = state.targetExercises.map(function(exercise, index) {
    return '<article class="target-item">'
      + '<div class="quiz-meta"><span>练习 ' + (index + 1) + '</span><span>' + escapeHtml(exercise.nodeName) + '</span><span>' + escapeHtml(exercise.difficulty) + '</span></div>'
      + '<label class="field"><span>' + escapeHtml(exercise.question) + '</span><textarea name="' + exercise.id + '" rows="3" placeholder="根据高亮路径作答"></textarea></label>'
      + '<small>期望关键词：' + exercise.expectedKeywords.map(escapeHtml).join("、") + '</small>'
      + '</article>';
  }).join("");

  form.innerHTML = html + '<button class="primary-button" type="submit">批改并标记薄弱节点</button>';
}

function renderSummary() {
  if (state.summaryMd) {
    setMarkdownContent($("#summaryView"), state.summaryMd);
    return;
  }

  if (state.summary) {
    const summary = state.summary;
    const keyPoints = summary.keyPoints || summary.points || [];
    const themes = summary.themes || (summary.overview ? [summary.overview] : []);
    const advice = summary.studyAdvice || summary.advice || [];
    $("#summaryView").innerHTML = `
      <div class="summary-block">
        <h3>${escapeHtml(summary.title || "结构化总结")}</h3>
        ${summary.overview ? `<p>${escapeHtml(summary.overview)}</p>` : ""}
      </div>
      <div class="summary-block">
        <h3>核心知识点</h3>
        <div class="keyword-row">${keyPoints.map((term) => `<span>${escapeHtml(term)}</span>`).join("") || "<span>暂无</span>"}</div>
      </div>
      <div class="summary-block">
        <h3>资料主题</h3>
        <ul>${themes.map((theme) => `<li>${escapeHtml(theme)}</li>`).join("") || "<li>暂无主题</li>"}</ul>
      </div>
      <div class="summary-block">
        <h3>学习建议</h3>
        <ul>${advice.map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>结合图谱路径复盘关键片段。</li>"}</ul>
      </div>
    `;
    return;
  }

  const summary = summarizeKnowledgeBase(state.kb);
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
  if (!state.quiz.length) {
    state.quiz = generateQuiz(state.kb, 5);
  }
  $("#quizForm").innerHTML = state.quiz
    .map((item, index) => `
      <article class="quiz-item">
        <div class="quiz-meta">
          <span>Q${index + 1}</span>
          <span>${escapeHtml(item.difficulty || "practice")}</span>
          <span>${escapeHtml(item.type || (item.nodeName ? "targeted" : "short_answer"))}</span>
        </div>
        <label class="field">
          <span>${escapeHtml(item.question)}</span>
          <textarea name="${item.id}" rows="3" placeholder="输入你的答案"></textarea>
        </label>
        ${item.expectedKeywords?.length ? `<small>期望关键词：${item.expectedKeywords.map(escapeHtml).join("、")}</small>` : ""}
        <details ${item.answer ? "" : "hidden"}>
          <summary>查看参考答案</summary>
          <p>${escapeHtml(item.answer || "")}</p>
          <small>${escapeHtml(item.explanation || "")}</small>
        </details>
      </article>
    `)
    .join("");
  $("#quizForm").insertAdjacentHTML("beforeend", `<button class="primary-button" type="submit">提交批改</button>`);
}

function renderPlan() {
  const plan = generateStudyPlan(state.kb, {
    goal: $("#goalInput").value,
    days: $("#daysInput").value,
    level: $("#levelInput").value
  });

  $("#planView").innerHTML = plan
    .map((day) => `
      <article class="plan-card">
        <div class="plan-day">
          <div class="plan-day-head">Day ${day.day} · ${escapeHtml(day.title.replace(/^Day \d+: /, ""))}</div>
          <p>${escapeHtml(day.focus)} / ${day.minutes} 分钟</p>
          <ul>${day.tasks.map((task) => `<li>${escapeHtml(task)}</li>`).join("")}</ul>
        </div>
      </article>
    `)
    .join("");
}

function renderMetrics() {
  const question = $("#evalQuestion").value || DEFAULT_EVAL_QUESTION;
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
      <div class="metric-card">
        <span class="m-label">${label}</span>
        <strong class="m-val">${value}</strong>
      </div>
    `)
    .join("");
}

function renderQuizResult(result) {
  const resultBox = $("#quizResult");
  resultBox.innerHTML = `
    <strong>得分：${result.score} / ${result.total}</strong>
    <ul>${(result.feedback || []).map((item, index) => `<li>Q${index + 1}: ${escapeHtml(item.comment || item.nodeName || (item.correct ? "回答命中关键点。" : "建议回到引用片段补充关键点。"))}</li>`).join("")}</ul>
  `;
  resultBox.classList.add("visible");
}

var _notificationStyleInjected = false;
function showNotification(msg, type) {
  type = type || "info";
  if (!_notificationStyleInjected) {
    var style = document.createElement("style");
    style.textContent = "@keyframes slideIn{from{transform:translateY(20px);opacity:0}to{transform:translateY(0);opacity:1}}";
    document.head.appendChild(style);
    _notificationStyleInjected = true;
  }
  var n = document.createElement("div");
  n.style.cssText = "position:fixed;bottom:28px;right:28px;z-index:9999;padding:12px 20px;border-radius:10px;font-family:var(--font);font-size:14px;font-weight:700;box-shadow:var(--shadow-card);animation:slideIn .3s ease;background:" + (type === "warn" ? "rgba(255,229,0,.12)" : "var(--surface2)") + ";color:" + (type === "warn" ? "var(--yellow)" : "var(--text-head)") + ";border:1px solid " + (type === "warn" ? "rgba(255,229,0,.35)" : "var(--border-strong)") + ";";
  n.textContent = msg;
  document.body.appendChild(n);
  setTimeout(function() { n.remove(); }, 3000);
}

function showLoadingOverlay(container, message) {
  var existing = container.querySelector(".loading-overlay");
  if (existing) existing.remove();
  container.style.position = "relative";
  container.insertAdjacentHTML("beforeend",
    '<div class="loading-overlay"><div style="text-align:center"><div class="spinner"></div><p style="margin-top:12px;font-size:14px;font-weight:700;color:var(--text-muted)">' + escapeHtml(message || "处理中...") + '</p></div></div>'
  );
}

function hideLoadingOverlay(container) {
  var overlay = container.querySelector(".loading-overlay");
  if (overlay) overlay.remove();
}

function animatePipeline(final) {
  final = final !== false;
  var items = [
    ["解析资料", state.kb.stats.documents > 0],
    ["切分文本片段", state.kb.stats.chunks > 0],
    ["建立关键词向量索引", state.kb.stats.totalTerms > 0],
    ["生成问答、总结、出题能力", final]
  ];
  var list = document.getElementById("pipelineList");
  if (!list) return;
  list.innerHTML = "";
  var index = 0;
  function step() {
    if (index >= items.length) return;
    var item = items[index];
    var li = document.createElement("li");
    li.textContent = item[0];
    if (item[1]) li.className = "done";
    else li.className = "active";
    list.appendChild(li);
    index++;
    if (index < items.length && !item[1]) {
      setTimeout(step, 400);
    } else {
      step();
    }
  }
  step();
}

function addChat(role, text, isRich) {
  var log = document.getElementById("chatLog");
  if (!log) return;
  var article = document.createElement("article");
  article.className = "chat-bubble " + role + (isRich ? " rich" : "");
  if (role === "user") {
    article.innerHTML = "<span>你</span><p>" + escapeHtml(text) + "</p>";
  } else if (isRich) {
    setMarkdownContent(article, text);
  } else {
    article.innerHTML = "<span>KnowBook</span><p>" + escapeHtml(text) + "</p>";
  }
  log.appendChild(article);
  log.scrollTop = log.scrollHeight;
  return article;
}

function showChatLoading() {
  var log = document.getElementById("chatLog");
  if (!log) return null;
  var bubble = document.createElement("div");
  bubble.className = "chat-bubble bot loading";
  bubble.innerHTML = '<div class="dots"><span></span><span></span><span></span></div><span style="font-size:13px;color:var(--text-muted)">正在思考...</span>';
  log.appendChild(bubble);
  log.scrollTop = log.scrollHeight;
  return bubble;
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
        <small>概念标签：${(chunk.concepts?.length ? chunk.concepts : (chunk.matchedTerms?.length ? chunk.matchedTerms : inferCoreConcepts(chunk.text, 6))).map(escapeHtml).join("、") || "暂无概念标签"}</small>
        <p>${escapeHtml(chunk.text)}</p>
        <small>命中词：${(chunk.matchedTerms || []).map(escapeHtml).join("、") || "弱相关"}</small>
      </article>
    `)
    .join("");
}

function refreshAll() {
  syncStats();
  animatePipeline(true);
  renderDocuments();
  renderChunks();
  renderGraphData();
  renderSummary();
  renderQuiz();
  renderPlan();
  renderMetrics();
}

function applyKnowledgePayload({ knowledgeBase, graph, summary = null, summaryMd = null, aiStatus = null, ragflow = null }) {
  state.kb = knowledgeBase;
  state.graph = graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
  state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, DEFAULT_EVAL_QUESTION);
  state.quiz = generateQuiz(state.kb, 5);
  state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
  state.summary = summary;
  state.summaryMd = summaryMd;
  state.aiStatus = aiStatus;
  state.ragflow = ragflow;
  state.nodeMastery = {};
  state.lastAnswer = null;
}

async function rebuildKnowledgeBase(documents) {
  state.loading.kbBuilding = true;
  var totalTimer = createTimer("Total KB rebuild");
  var chunkTimer = createTimer("Chunking");
  state.documents = documents.length ? documents : getDefaultDocuments();
  chunkTimer.stop();

  if (state.apiMode) {
    showNotification("正在调用 Django 后端解析资料...", "info");
    try {
      console.log('[KnowBook] 正在发送 /api/ingest 请求...');
      refreshApiClient();
      var apiTimer = createTimer("API ingest");
      const payload = await state.apiClient.ingest(state.documents, { graphMode: selectedGraphMode() });
      apiTimer.stop();
      console.log('[KnowBook] /api/ingest 请求成功:', payload);
      applyKnowledgePayload(payload);
      setApiMessage("资料已发送到 Django 后端解析。", "ok");
    } catch (error) {
      console.error('[KnowBook] /api/ingest 请求失败:', error);
      var localKb = buildKnowledgeBase(state.documents);
      applyKnowledgePayload({
        knowledgeBase: localKb,
        graph: extractKnowledgeGraph(localKb, { graphMode: selectedGraphMode() }),
      });
      setApiMessage("Django API 不可用，已退回本地模拟：" + error.message, "error");
    }
  } else {
    var kbTimer = createTimer("buildKnowledgeBase");
    var localKb = buildKnowledgeBase(state.documents);
    kbTimer.stop();
    var graphTimer = createTimer("Graph extraction");
    var localGraph = extractKnowledgeGraph(localKb, { graphMode: selectedGraphMode() });
    graphTimer.stop();
    applyKnowledgePayload({ knowledgeBase: localKb, graph: localGraph });
  }

  var totalResult = totalTimer.stop();
  var timing = state.timings = {
    documents: state.kb.stats.documents,
    chunks: state.kb.stats.chunks,
    characters: state.kb.stats.characters,
    totalMs: totalResult.elapsed
  };
  console.log('[KnowBook] KB rebuild complete:', timing);
  state.loading.kbBuilding = false;
  refreshAll();
  showNotification("知识库建立完成 (" + state.kb.stats.chunks + " 片段, " + (timing.totalMs || "?") + "ms)", "info");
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
  // 防止所有 form 默认提交行为（避免页面刷新）
  $$("form").forEach((form) => {
    form.addEventListener("submit", (e) => e.preventDefault());
  });

  // 防止 file input 选择文件后页面刷新
  $("#fileInput").addEventListener("change", (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.target.files.length) {
      showNotification("已选择 " + e.target.files.length + " 个文件，点击「建立知识库」开始解析", "info");
    }
  });

  $$(".nav-button").forEach((button) => {
    button.addEventListener("click", (e) => {
      e.preventDefault();
      setActiveTab(button.dataset.tab);
    });
  });

  $("#loadSampleBtn").addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    $("#sourceText").value = "";
    rebuildKnowledgeBase(getDefaultDocuments());
    setActiveTab("workspace");
  });

  $("#clearBtn").addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    $("#sourceText").value = "";
    $("#fileInput").value = "";
    rebuildKnowledgeBase([]);
  });

  $("#buildKbBtn").addEventListener("click", async (e) => {
    e.preventDefault();
    e.stopPropagation();
    console.log('[KnowBook] 建立知识库按钮被点击');
    const pasted = $("#sourceText").value.trim();
    const uploaded = $("#fileInput").files.length ? await readFiles($("#fileInput").files) : [];
    const documents = [
      ...uploaded,
      ...(pasted ? [{ name: "粘贴资料.md", text: pasted }] : [])
    ];
    await rebuildKnowledgeBase(documents);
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
    $("#questionInput").value = "";
    $("#questionInput").disabled = true;

    var loadingBubble = showChatLoading();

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
        result = answerQuestion(state.kb, question);
        setApiMessage("Django API 问答失败，已退回本地模拟：" + error.message, "error");
      }
    } else {
      result = answerQuestion(state.kb, question);
      state.graphPath = highlightKnowledgePath(state.graph, result, question);
      state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    }

    if (loadingBubble) loadingBubble.remove();
    state.lastAnswer = result;
    state.graph = state.graph ?? extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
    state.graphPath = state.graphPath ?? highlightKnowledgePath(state.graph, result, question);
    addChat("assistant", result.answerMd || result.answer, Boolean(result.answerMd));
    renderCitations(result);
    renderGraphData();
    renderMetrics();
    $("#questionInput").disabled = false;
    $("#questionInput").focus();
  });

  $("#graphBtn").addEventListener("click", (e) => {
    e.preventDefault();
    state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
    state.graphPath = highlightKnowledgePath(state.graph, state.lastAnswer, $("#questionInput").value || DEFAULT_EVAL_QUESTION);
    state.targetExercises = generateTargetedExercises(state.kb, state.graph, state.graphPath, 3);
    renderGraphData();
  });

  $("#jsonBtn").addEventListener("click", (e) => {
    e.preventDefault();
    $("#graphJson").classList.toggle("visible");
  });

  $("#summaryBtn").addEventListener("click", async (e) => {
    e.preventDefault();
    if (state.apiMode) {
      try {
        refreshApiClient();
        const payload = await state.apiClient.summary();
        state.summary = payload.summary ?? state.summary;
        state.summaryMd = payload.summaryMd ?? state.summaryMd;
        setApiMessage("结构化总结来自 Django API。", "ok");
      } catch (error) {
        setApiMessage("Django API 总结失败，已使用本地总结：" + error.message, "error");
      }
    }
    renderSummary();
  });

  $("#quizBtn").addEventListener("click", async (e) => {
    e.preventDefault();
    if (state.apiMode) {
      try {
        refreshApiClient();
        const payload = await state.apiClient.generatePractice(5);
        state.quiz = (payload.questions || []).slice(0, 5);
        setApiMessage("练习题来自 Django API。", "ok");
      } catch (error) {
        state.quiz = generateQuiz(state.kb, 5);
        setApiMessage("Django API 出题失败，已退回本地出题：" + error.message, "error");
      }
    } else {
      state.quiz = generateQuiz(state.kb, 5);
    }
    renderQuiz();
    $("#quizResult").innerHTML = "";
    $("#quizResult").classList.remove("visible");
  });

  $("#quizForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answers = Object.fromEntries(form.entries());
    const apiGradable = state.quiz.length && state.quiz.every((item) => item.expectedKeywords && item.nodeId);
    let result;
    if (state.apiMode && apiGradable) {
      try {
        refreshApiClient();
        result = await state.apiClient.gradePractice(state.quiz, answers);
        setApiMessage("自动出题批改来自 Django API。", "ok");
      } catch (error) {
        result = gradeTargetedExercises(state.quiz, answers);
        setApiMessage("Django API 批改失败，已退回本地批改：" + error.message, "error");
      }
    } else if (apiGradable) {
      result = gradeTargetedExercises(state.quiz, answers);
    } else {
      result = gradeQuiz(state.quiz, answers);
    }
    renderQuizResult(result);
  });

  $("#planBtn").addEventListener("click", function(e) {
    e.preventDefault();
    renderPlan();
    showNotification("学习路线已生成", "info");
  });
  $("#evalBtn").addEventListener("click", (e) => {
    e.preventDefault();
    renderMetrics();
  });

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
    var resultBox = document.getElementById("targetPracticeResult");
    if (resultBox) {
      resultBox.innerHTML = '<strong>针对性练习得分：' + result.score + ' / ' + result.total + '</strong>'
        + '<ul>' + result.feedback.map(function(item) {
          return '<li><strong>' + escapeHtml(item.nodeName) + '</strong>（掌握度：' + Math.round(item.mastery * 100) + '%）：' + escapeHtml(item.comment || (item.correct ? "已命中关键点。" : "建议回到引用片段补充关键点。")) + '</li>';
        }).join("") + '</ul>';
      resultBox.style.display = "block";
    }

    // Only refresh the graph node colors (don't re-render exercises)
    if (graphChart) {
      var weakIds = new Set(Object.keys(state.nodeMastery).filter(function(id) { return state.nodeMastery[id] < 0.6; }));
      graphChart.setOption({
        series: [{
          data: state.graph.nodes.map(function(node) {
            return {
              id: node.id,
              itemStyle: {
                color: weakIds.has(node.id) ? "#d95f43" : getGraphNodeColor(node),
                borderColor: weakIds.has(node.id) ? "#9d2c17" : "#ffffff",
                borderWidth: weakIds.has(node.id) ? 3 : 1
              }
            };
          })
        }]
      });
    }
    renderPathInsight();
  });

  window.addEventListener("resize", () => {
    graphChart?.resize();
  });
}

state.graph = extractKnowledgeGraph(state.kb, { graphMode: selectedGraphMode() });
state.graphPath = highlightKnowledgePath(state.graph, null, DEFAULT_EVAL_QUESTION);
bindEvents();
refreshAll();
addChat("assistant", "示例知识库已载入。你可以直接提问，也可以在工作台上传或粘贴自己的资料。");
renderCitations({ retrieved: state.kb.chunks.slice(0, 3).map((chunk) => ({ ...chunk, score: 0, matchedTerms: [] })) });

