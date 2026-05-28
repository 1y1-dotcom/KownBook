import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";

import {
  buildKnowledgeBase,
  answerQuestion,
  chunkText,
  AUTO_CHUNK_PROFILE,
  DEFAULT_CHUNK_OPTIONS,
  generateQuiz,
  generateTargetedExercises,
  gradeTargetedExercises,
  gradeQuiz,
  generateStudyPlan,
  highlightKnowledgePath,
  inferCoreConcepts,
  extractKnowledgeGraph,
  normalizeChunkOptions,
  summarizeKnowledgeBase,
  estimateRagMetrics
} from "../frontend/src/app-core.js";

const sampleText = `
TCP 三次握手用于确认客户端和服务端的发送能力、接收能力都正常，并同步初始序列号。
如果只有两次握手，服务端无法确认客户端是否收到了自己的确认响应，可能导致连接状态不一致。
UDP 不建立连接，传输开销低，但不保证可靠到达。
流量控制解决接收方来不及接收的问题，拥塞控制解决网络整体拥堵的问题。
RAG 系统应该先检索资料片段，再让模型基于资料回答，并展示引用来源。
`;

test("buildKnowledgeBase chunks text and preserves citation metadata", () => {
  const kb = buildKnowledgeBase([
    { name: "计算机网络.md", text: sampleText }
  ], { chunkSize: 180, overlap: 20 });

  assert.equal(kb.documents.length, 1);
  assert.ok(kb.chunks.length >= 2);
  assert.equal(kb.chunks[0].source, "计算机网络.md");
  assert.equal(kb.chunks[0].chunkIndex, 1);
  assert.ok(kb.chunks[0].concepts.length > 0);
  assert.ok(kb.stats.totalTerms > 0);
});

test("inferCoreConcepts extracts domain tags for systems markdown chunks", () => {
  const text = `
  操作系统通过虚拟内存为每个进程提供独立地址空间，MMU 负责地址翻译。
  int 使用补码表示有符号整数，符号位参与溢出判断。
  memcpy 和 copy_from_kernel 需要区分用户态与内核边界，KSIZE 限制复制长度。
  float 由符号位、exp 和 frac 组成，double 提供更高精度。
  `;
  const concepts = inferCoreConcepts(text, 12);

  assert.ok(concepts.includes("操作系统"));
  assert.ok(concepts.includes("虚拟内存"));
  assert.ok(concepts.includes("补码"));
  assert.ok(concepts.includes("memcpy"));
  assert.ok(concepts.includes("copy_from_kernel"));
  assert.ok(concepts.includes("float"));
  assert.ok(!concepts.includes("资料"));
});

test("buildKnowledgeBase concepts feed retrieval citations and graph nodes", () => {
  const kb = buildKnowledgeBase([
    {
      name: "csapp.md",
      text: "补码用于表示有符号整数，虚拟内存通过 MMU 完成地址翻译，memcpy 需要关注用户态和内核边界。"
    }
  ]);
  const result = answerQuestion(kb, "补码和虚拟内存分别是什么？");
  const graph = extractKnowledgeGraph(kb, { graphMode: "auto" });

  assert.ok(kb.chunks[0].concepts.includes("补码"));
  assert.ok(kb.chunks[0].concepts.includes("虚拟内存"));
  assert.ok(result.citations[0].concepts.includes("补码"));
  assert.ok(result.retrieved[0].concepts.includes("虚拟内存"));
  assert.ok(graph.nodes.some((node) => node.name === "补码"));
  assert.ok(graph.nodes.some((node) => node.name === "虚拟内存"));
});

test("normalizeChunkOptions applies new defaults and safe clamping", () => {
  assert.deepEqual(DEFAULT_CHUNK_OPTIONS, {
    chunkSize: 900,
    overlap: 180,
    minChunkSize: 180,
    maxChunkSize: 2000,
    minOverlap: 0,
    maxOverlap: 400,
    minGap: 20
  });

  assert.deepEqual(normalizeChunkOptions({}), {
    chunkSize: 900,
    overlap: 180
  });

  assert.deepEqual(normalizeChunkOptions({ chunkSize: 90, overlap: 999 }), {
    chunkSize: 180,
    overlap: 160
  });

  assert.deepEqual(normalizeChunkOptions({ chunkSize: 2200, overlap: 390 }), {
    chunkSize: 2000,
    overlap: 390
  });
});

test("chunkText keeps making progress when overlap is too large", () => {
  const text = "第一句介绍 TCP。第二句介绍三次握手。第三句介绍引用来源。第四句介绍知识图谱。";
  const chunks = chunkText(text, { chunkSize: 180, overlap: 400 });

  assert.ok(chunks.length >= 1);
  assert.ok(chunks.every((chunk) => chunk.length <= 180));
});

test("default chunking uses automatic semantic boundaries for taggable retrieval chunks", () => {
  const text = `# TCP 连接建立
TCP 三次握手用于确认客户端和服务端的发送能力、接收能力，并同步初始序列号。
如果只有两次握手，服务端无法确认客户端是否收到自己的确认响应。

# RAG 检索增强
RAG 系统先检索资料片段，再让模型基于资料回答，并展示引用来源。
向量索引用于把问题匹配到语义相关的片段。`;
  const chunks = chunkText(text);
  const kb = buildKnowledgeBase([{ name: "auto.md", text }]);

  assert.ok(chunks.length >= 2);
  assert.ok(chunks[0].includes("TCP"));
  assert.ok(chunks[1].includes("RAG"));
  assert.equal(kb.chunkOptions.mode, AUTO_CHUNK_PROFILE.mode);
  assert.equal(kb.chunkOptions.semantic, true);
  assert.ok(kb.chunks.every((chunk) => chunk.concepts.length > 0));
  assert.ok(kb.chunks.every((chunk) => chunk.purpose));
});

test("answerQuestion retrieves relevant chunks and includes citations", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const result = answerQuestion(kb, "为什么 TCP 需要三次握手？");

  assert.ok(result.answer.includes("TCP"));
  assert.ok(result.answer.includes("根据资料"));
  assert.ok(result.citations.length >= 1);
  assert.ok(result.citations[0].source.includes("计算机网络"));
  assert.ok(result.retrieved[0].score > 0);
});

test("answerQuestion refuses unsupported questions", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const result = answerQuestion(kb, "量子计算的 Shor 算法是什么？");

  assert.match(result.answer, /资料中没有明确提到/);
  assert.equal(result.citations.length, 0);
});

test("generateQuiz produces gradable questions from knowledge chunks", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const quiz = generateQuiz(kb, 4);

  assert.equal(quiz.length, 4);
  assert.ok(quiz.every((item) => item.question && item.answer && item.explanation));

  const graded = gradeQuiz(quiz, {
    [quiz[0].id]: quiz[0].answer,
    [quiz[1].id]: "随便写一点"
  });

  assert.equal(graded.total, 4);
  assert.ok(graded.score >= 1);
  assert.ok(graded.feedback.length === 4);
});

test("summary, study plan, and metrics reflect the current knowledge base", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const summary = summarizeKnowledgeBase(kb);
  const plan = generateStudyPlan(kb, {
    goal: "期末复习",
    days: 3,
    level: "基础一般"
  });
  const metrics = estimateRagMetrics(kb, "TCP 三次握手", answerQuestion(kb, "TCP 三次握手"));

  assert.ok(summary.keyPoints.length > 0);
  assert.equal(plan.length, 3);
  assert.ok(plan[0].tasks.length >= 2);
  assert.ok(metrics.contextPrecision >= 0);
  assert.ok(metrics.estimatedCostTokens > 0);
});

test("extractKnowledgeGraph returns ECharts-ready nodes and relations", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const graph = extractKnowledgeGraph(kb);

  assert.ok(graph.nodes.length >= 5);
  assert.ok(graph.links.length >= 4);
  assert.ok(graph.categories.some((category) => category.name === "核心概念"));
  assert.ok(graph.nodes.every((node) => node.id && node.name && node.category));
  assert.ok(graph.links.every((link) => link.source && link.target && link.value));
});

test("extractKnowledgeGraph builds roadmap source, prerequisites, and one next node", () => {
  const kb = buildKnowledgeBase([
    {
      name: "rmq.md",
      text: "二维 RMQ 问题、静态区间查询、ST表、二维前缀和、线段树高频更新。ST表和二维前缀和适合静态查询，线段树适合高频更新。"
    }
  ]);
  const graph = extractKnowledgeGraph(kb, { graphMode: "algorithm_problem_solution" });
  const roadmap = graph.roadmap;

  assert.ok(roadmap.sourceNodeId);
  assert.ok(roadmap.nodes.length >= graph.nodes.length);
  assert.ok(roadmap.nodes.every((entry) => !Array.isArray(entry.nextNodeId)));

  const routeNodeIds = graph.learningRoute.map((step) => step.nodeId).filter(Boolean);
  const lastRouteEntry = roadmap.nodes.find((entry) => entry.nodeId === routeNodeIds.at(-1));
  assert.ok(lastRouteEntry.prerequisiteNodeIds.includes(routeNodeIds[0]));
  assert.ok(lastRouteEntry.directPrerequisiteNodeIds.length >= 1);
});

test("highlightKnowledgePath maps a RAG answer to related graph nodes", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const graph = extractKnowledgeGraph(kb);
  const answer = answerQuestion(kb, "TCP 三次握手为什么不是两次？");
  const path = highlightKnowledgePath(graph, answer, "TCP 三次握手为什么不是两次？");

  assert.ok(path.nodeIds.length >= 2);
  assert.ok(path.focusNodeId);
  assert.ok(path.explanation.includes("高亮"));
});

test("targeted exercises and grading mark weak graph nodes", () => {
  const kb = buildKnowledgeBase([{ name: "计算机网络.md", text: sampleText }]);
  const graph = extractKnowledgeGraph(kb);
  const answer = answerQuestion(kb, "TCP 三次握手为什么不是两次？");
  const path = highlightKnowledgePath(graph, answer, "TCP 三次握手为什么不是两次？");
  const exercises = generateTargetedExercises(kb, graph, path, 3);

  assert.equal(exercises.length, 3);
  assert.ok(exercises.every((exercise) => exercise.nodeId && exercise.question && exercise.expectedKeywords.length));

  const result = gradeTargetedExercises(exercises, {
    [exercises[0].id]: "",
    [exercises[1].id]: exercises[1].expectedKeywords.join(" ")
  });

  assert.equal(result.total, 3);
  assert.ok(result.weakNodeIds.includes(exercises[0].nodeId));
  assert.ok(result.nodeMastery[exercises[0].nodeId] < 0.6);
});

test("index html keeps source textarea closed before app script", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");
  const sourceTextarea = html.match(/<textarea[^>]*id="sourceText"[^>]*>[\s\S]*?<\/textarea>/);

  assert.ok(sourceTextarea, "source textarea should be present and closed");
  assert.match(sourceTextarea[0], /placeholder="[^"]*"/);
  assert.ok(!sourceTextarea[0].includes("<script"), "app script must not be swallowed by textarea markup");
});

test("index html keeps quoted attributes balanced", () => {
  const lines = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8").split(/\r?\n/);
  const unbalanced = lines
    .map((line, index) => ({ line: index + 1, quotes: (line.match(/"/g) ?? []).length }))
    .filter((item) => item.quotes % 2 !== 0)
    .map((item) => item.line);

  assert.deepEqual(unbalanced, []);
});

test("api client checks the live Django health endpoint", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "api-client.js"), "utf8");

  assert.match(src, /baseUrl/);
  assert.match(src, /\/api\/health/);
  assert.match(src, /fetch/);
});

test("api client asks Django API instead of hard-coded chat answers", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "api-client.js"), "utf8");

  assert.match(src, /\/api\/ask/);
  assert.match(src, /ask\s*\(/);
});

test("index html imports markdown files as first-class documents", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /accept="[^"]*\.md[^"]*\.markdown[^"]*\.mdx/);
  assert.match(html, /\.md/);

  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app-core.js"), "utf8");
  assert.match(appSrc, /documentFormat/);
  assert.match(appSrc, /text\/plain/);
});

test("index html removes manual chunk sliders and explains automatic semantic chunking", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.doesNotMatch(html, /id="chunkSize"/);
  assert.doesNotMatch(html, /id="overlap"/);
  assert.match(html, /class="auto-chunk-card"/);
  assert.match(html, /自动语义切分/);
});

test("app-core derives downstream features from uploaded documents", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "app-core.js"), "utf8");

  assert.match(src, /buildSummaryFromDocuments/);
  assert.match(src, /extractKnowledgeGraph/);
  assert.match(src, /sentenceSnippets/);
  assert.match(src, /relevantSnippets/);
  assert.match(src, /localCitationsFromDocuments/);
  assert.doesNotMatch(src, /const quizData=\[/);
  assert.doesNotMatch(src, /const nodes=\[/);
});

test("app renders deep AI chunks, answer sections, and graph explanations", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");

  assert.match(src, /renderNodeExplanation/);
  assert.match(src, /knowledgeBaseGrounding/);
  assert.match(src, /modelExpansion/);
  assert.match(src, /explainGraphNode/);
  assert.match(src, /renderLearningRoute/);
});

test("app-core renders answer and summary markdown when backend supplies md fields", () => {
  const coreSrc = readFileSync(join(process.cwd(), "frontend", "src", "app-core.js"), "utf8");
  const mdSrc = readFileSync(join(process.cwd(), "frontend", "src", "markdown.js"), "utf8");

  assert.match(mdSrc, /export function renderMarkdown\(/);
  assert.match(mdSrc, /setMarkdownContent/);
  assert.match(mdSrc, /enhanceMathRendering/);
  assert.match(mdSrc, /renderInlineMarkdown/);
  assert.match(coreSrc, /export \{.*renderMarkdown.*\} from/);
});

test("app removes artificial ingest delay and promotes rich answer cards", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");
  const css = readFileSync(join(process.cwd(), "frontend", "styles", "main.css"), "utf8");

  assert.doesNotMatch(html, /setTimeout\(run,600\)/);
  assert.match(css, /\.chat-bubble\.bot\.rich/);
});

test("extractKnowledgeGraph uses domain mode while preserving extracted concept nodes", () => {
  const kb = buildKnowledgeBase([
    {
      name: "csapp.md",
      text: "# 第一章 信息的表示与处理\n## 1.1 信息存储\n补码和字节序是核心概念。公式：x = B2U(X)。\n## 1.2 常考对比\n高频考法：不要混淆补码和原码。"
    }
  ]);
  const graph = extractKnowledgeGraph(kb, { graphMode: "auto" });

  assert.equal(graph.mode, "systems_layered");
  assert.ok(graph.allowedNodeTypes.includes("kernel"));
  assert.ok(graph.allowedNodeTypes.includes("mechanism"));
  assert.ok(graph.nodes.some((node) => node.name === "补码"));
  assert.ok(graph.nodes.some((node) => node.name === "原码"));
  assert.ok(graph.links.some((link) => ["maps_to", "implements", "triggers", "cooccur"].includes(link.type)));
});

test("extractKnowledgeGraph keeps compatibility modes and adds dynamic concept nodes", () => {
  const systemsKb = buildKnowledgeBase([
    {
      name: "csapp.md",
      text: "C 语言指针映射到虚拟内存，MMU 负责地址翻译，缺页异常由内核处理。"
    }
  ]);
  const systemsGraph = extractKnowledgeGraph(systemsKb, { graphMode: "auto" });

  assert.equal(systemsGraph.mode, "systems_layered");
  assert.ok(systemsGraph.nodes.some((node) => node.name === "虚拟内存"));
  assert.ok(systemsGraph.links.some((link) => ["maps_to", "implements", "triggers"].includes(link.type)));

  const fullstackKb = buildKnowledgeBase([
    {
      name: "stack.md",
      text: "Next.js Server Component fetches data with Prisma and is styled by Tailwind CSS."
    }
  ]);
  const fullstackGraph = extractKnowledgeGraph(fullstackKb, { graphMode: "auto" });

  assert.equal(fullstackGraph.mode, "fullstack_component_dependency");
  assert.ok(fullstackGraph.nodes.some((node) => node.name === "Server Component"));
  assert.ok(fullstackGraph.links.some((link) => link.type === "fetches_data_with"));

  const chapterKb = buildKnowledgeBase([
    {
      name: "rmq.md",
      text: "# RMQ 专题\n二维前缀和适合静态矩形求和，但要先理解一维前缀和。高频考法：区分二维前缀和和线段树。"
    }
  ]);
  const chapterGraph = extractKnowledgeGraph(chapterKb, { graphMode: "auto" });

  assert.equal(chapterGraph.mode, "algorithm_problem_solution");
  assert.ok(chapterGraph.nodes.some((node) => node.name === "二维前缀和"));
  assert.ok(chapterGraph.nodes.some((node) => node.name === "线段树"));
  assert.ok(chapterGraph.links.some((link) => ["solves", "implements", "alternative"].includes(link.type)));
});

test("index html exposes graph mode selector and sends graphMode to ingest", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /id="graphMode"/);
  assert.match(html, /value="auto"/);
  assert.match(html, /chapter_learning_route/);
  assert.match(html, /algorithm_problem_solution/);
  assert.match(html, /systems_layered/);
  assert.match(html, /fullstack_component_dependency/);

  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");
  assert.match(appSrc, /selectedGraphMode/);
  assert.match(appSrc, /ingest\(state\.documents,\s*\{\s*graphMode: selectedGraphMode\(\)\s*\}\)/);
  assert.doesNotMatch(appSrc, /chunkSize/);
  assert.doesNotMatch(appSrc, /overlap/);
});

test("app renders mode-aware graph metadata", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");

  assert.match(src, /categories/);
  assert.match(src, /withLearningRoute/);
  assert.match(src, /renderGraphData/);
});

test("app renders learning route as the primary graph view", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");
  assert.match(html, /id="learningRouteView"/);

  const src = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");
  assert.match(src, /renderLearningRoute/);
  assert.match(src, /learningRoute/);
  assert.match(src, /branchOptions/);
  assert.match(src, /whyLearnNow/);
  assert.match(src, /前置知识/);
  assert.match(src, /推荐后置/);
  assert.match(src, /node-link-button/);

  const coreSrc = readFileSync(join(process.cwd(), "frontend", "src", "app-core.js"), "utf8");
  assert.match(coreSrc, /extendsTo/);
  assert.match(coreSrc, /buildLearningRouteFromGraph/);
  assert.match(coreSrc, /buildGraphRoadmap/);
});

test("app graph renderer survives missing ECharts and renders categories", () => {
  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");

  assert.match(appSrc, /window\.echarts/);
  assert.match(appSrc, /chart-fallback/);
  assert.match(appSrc, /categories/);
});

test("app wires backend summary, practice generation, and practice grading", () => {
  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");

  assert.match(appSrc, /summaryMd/);
  assert.match(appSrc, /state\.apiClient\.summary\(\)/);
  assert.match(appSrc, /state\.apiClient\.generatePractice\(5\)/);
  assert.match(appSrc, /state\.apiClient\.gradePractice\(state\.quiz, answers\)/);
  assert.match(appSrc, /gradeTargetedExercises\(state\.quiz, answers\)/);
});

test("API returned targeted exercises are not overwritten by graph re-render", () => {
  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");

  assert.match(appSrc, /function renderTargetExercises\(options = \{\}\)/);
  assert.match(appSrc, /options\.regenerate \|\| !state\.targetExercises\.length/);
  assert.match(appSrc, /payload\.exercises \?\? generateTargetedExercises/);
  assert.doesNotMatch(appSrc, /function renderTargetExercises\(\) \{\s*state\.targetExercises =/);
});

test("route and metrics markup matches available CSS classes", () => {
  const appSrc = readFileSync(join(process.cwd(), "frontend", "src", "app.js"), "utf8");
  const css = readFileSync(join(process.cwd(), "frontend", "styles", "main.css"), "utf8");

  assert.match(appSrc, /class="plan-day"/);
  assert.match(appSrc, /class="plan-day-head"/);
  assert.match(appSrc, /class="metric-card"/);
  assert.match(appSrc, /class="m-label"/);
  assert.match(appSrc, /class="m-val"/);

  for (const selector of [".summary-block", ".keyword-row", ".quiz-meta", ".target-item", ".insight-row", ".empty", ".chart-fallback"]) {
    assert.match(css, new RegExp(selector.replace(".", "\\.")));
  }
});

test("npm scripts and README expose the supported local workflow", () => {
  const pkg = JSON.parse(readFileSync(join(process.cwd(), "package.json"), "utf8"));
  const readme = readFileSync(join(process.cwd(), "README.md"), "utf8");

  assert.equal(pkg.scripts.start, "npm run api");
  assert.match(pkg.scripts.api, /scripts\/run-python\.mjs backend\/manage\.py runserver 127\.0\.0\.1:5000/);
  assert.match(pkg.scripts.serve, /scripts\/static-server\.mjs frontend 4173/);
  assert.match(pkg.scripts["test:backend"], /unittest discover -s backend\/tests -v/);
  assert.match(readme, /npm run serve/);
  assert.match(readme, /npm run api/);
  assert.match(readme, /npm run test:backend/);
  assert.match(readme, /npm run test:all/);
});

function extractFunctionSource(html, name) {
  let start = html.indexOf(`function ${name}(`);
  if (start === -1) start = html.indexOf(`export function ${name}(`);
  assert.notEqual(start, -1, `${name} should exist in source modules`);
  const bodyStart = html.indexOf("{", start);
  let depth = 0;
  for (let index = bodyStart; index < html.length; index += 1) {
    const char = html[index];
    if (char === "{") depth += 1;
    if (char === "}") {
      depth -= 1;
      if (depth === 0) {
        return html.slice(start, index + 1);
      }
    }
  }
  throw new Error(`Unable to extract function ${name}`);
}

function loadMarkdownRenderer() {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "markdown.js"), "utf8");
  const script = [
    extractFunctionSource(src, "escapeHtml"),
    extractFunctionSource(src, "renderInlineMarkdown"),
    extractFunctionSource(src, "renderMarkdown"),
    "globalThis.__renderMarkdown = renderMarkdown;"
  ].join("\n\n");
  const context = { globalThis: {} };
  vm.runInNewContext(script, context);
  return context.globalThis.__renderMarkdown;
}

test("renderMarkdown supports heading levels, nested lists, ordered lists, bold, and code", () => {
  const renderMarkdown = loadMarkdownRenderer();
  const html = renderMarkdown(`# Main Title

## Section Title

### Detail Title

- Parent item
  - Child item
1. Step one
2. Step two

Text with **bold** and \`code\`.`);

  assert.match(html, /<h1>Main Title<\/h1>/);
  assert.match(html, /<h2>Section Title<\/h2>/);
  assert.match(html, /<h3>Detail Title<\/h3>/);
  assert.match(html, /<ul><li>Parent item<ul><li>Child item<\/li><\/ul><\/li><\/ul>/);
  assert.match(html, /<ol><li>Step one<\/li><li>Step two<\/li><\/ol>/);
  assert.match(html, /<strong>bold<\/strong>/);
  assert.match(html, /<code>code<\/code>/);
});

test("renderMarkdown preserves inline and block math nodes for KaTeX enhancement", () => {
  const renderMarkdown = loadMarkdownRenderer();
  const html = renderMarkdown(`公式示例：$x^2 + y^2 = z^2$

$$
\\int_0^1 x^2 \\, dx
$$`);

  assert.match(html, /<span class="math-inline" data-math="x\^2 \+ y\^2 = z\^2">x\^2 \+ y\^2 = z\^2<\/span>/);
  assert.match(html, /<div class="math-block" data-math="\\int_0\^1 x\^2 \\, dx">\\int_0\^1 x\^2 \\, dx<\/div>/);
});
