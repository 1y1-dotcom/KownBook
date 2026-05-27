import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";

import {
  buildKnowledgeBase,
  answerQuestion,
  chunkText,
  DEFAULT_CHUNK_OPTIONS,
  generateQuiz,
  generateTargetedExercises,
  gradeTargetedExercises,
  gradeQuiz,
  generateStudyPlan,
  highlightKnowledgePath,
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
  assert.ok(kb.stats.totalTerms > 0);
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

test("index html checks the live Django health endpoint", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /fetch\(`\$\{baseUrl\.replace\(/);
  assert.match(html, /\/api\/health/);
  assert.doesNotMatch(html, /本地模拟模式运行中，无法连接真实后端/);
});

test("index html asks Django API instead of hard-coded chat answers", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /\/api\/ask/);
  assert.match(html, /askDjango/);
  assert.doesNotMatch(html, /const mockAnswers/);
});

test("index html imports markdown files as first-class documents", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /accept="[^"]*\.md[^"]*\.markdown[^"]*\.mdx/);
  assert.match(html, /readImportedDocuments/);
  assert.match(html, /format:\s*documentFormat\(file\.name\)/);
  assert.match(html, /text\/markdown/);
});

test("index html exposes the new chunk slider defaults and upper bounds", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /id="chunkSizeValue">900</);
  assert.match(html, /id="chunkSize"[^>]*max="2000"[^>]*step="20"[^>]*value="900"/);
  assert.match(html, /id="overlapValue">180</);
  assert.match(html, /id="overlap"[^>]*max="400"[^>]*step="20"[^>]*value="180"/);
});

test("index html derives downstream features from uploaded documents", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /extractDocKeywords/);
  assert.match(html, /buildGraphFromDocuments/);
  assert.match(html, /buildSummaryFromDocuments/);
  assert.match(html, /buildQuizFromDocuments/);
  assert.match(html, /buildStudyPlanFromDocuments/);
  assert.match(html, /relevantSnippets/);
  assert.match(html, /localCitationsFromDocuments/);
  assert.doesNotMatch(html, /const quizData=\[/);
  assert.doesNotMatch(html, /const nodes=\[/);
});

test("index html renders deep AI chunks, answer sections, and graph explanations", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /renderKnowledgeBaseChunks/);
  assert.match(html, /chunk\.title/);
  assert.match(html, /chunk\.concepts/);
  assert.match(html, /chunk\.difficulty/);
  assert.match(html, /fromKnowledgeBase/);
  assert.match(html, /modelSupplement/);
  assert.match(html, /knowledgeBaseGrounding/);
  assert.match(html, /modelExpansion/);
  assert.match(html, /learningPath/);
  assert.match(html, /depthProfile/);
});

test("index html renders answer and summary markdown when backend supplies md fields", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /function renderMarkdown\(/);
  assert.match(html, /answer\.answerMd\s*\|\|\s*answer\.answer/);
  assert.match(html, /summary\.summaryMd\s*\|\|\s*currentAiPayload\?\.summaryMd/);
  assert.match(html, /innerHTML\s*=\s*renderMarkdown\(/);
});

test("index html removes artificial ingest delay and promotes rich answer cards", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.doesNotMatch(html, /setTimeout\(run,600\)/);
  assert.match(html, /\.chat-bubble\.bot\.rich/);
  assert.match(html, /loading\.classList\.add\('rich'\)/);
});

test("extractKnowledgeGraph auto-detects algorithm problem-solution mode", () => {
  const kb = buildKnowledgeBase([
    {
      name: "rmq.md",
      text: "二维 RMQ 问题、静态区间极速查询、ST表、二维前缀和、线段树高频更新。"
    }
  ]);
  const graph = extractKnowledgeGraph(kb, { graphMode: "auto" });

  assert.equal(graph.mode, "algorithm_problem_solution");
  assert.ok(graph.allowedRelationTypes.includes("alternative"));
  assert.ok(graph.nodes.some((node) => node.name === "ST表"));
  assert.ok(graph.nodes.some((node) => node.name === "二维前缀和"));
});

test("extractKnowledgeGraph builds systems and fullstack template graphs", () => {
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
});

test("index html exposes graph mode selector and sends graphMode to ingest", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /id="graphMode"/);
  assert.match(html, /value="auto"/);
  assert.match(html, /algorithm_problem_solution/);
  assert.match(html, /systems_layered/);
  assert.match(html, /fullstack_component_dependency/);
  assert.match(html, /graphMode:\s*document\.getElementById\('graphMode'\)\.value/);
});

test("index html renders mode-aware graph metadata", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /graphData\.modeLabel/);
  assert.match(html, /graphData\.detection/);
  assert.match(html, /allowedRelationTypes/);
});

test("index html renders learning route as the primary graph view", () => {
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");

  assert.match(html, /id="learningRouteView"/);
  assert.match(html, /function renderLearningRoute/);
  assert.match(html, /learningRoute/);
  assert.match(html, /branchOptions/);
  assert.match(html, /whyLearnNow/);
  assert.match(html, /extendsTo/);
});

function extractFunctionSource(html, name) {
  const signature = `function ${name}(`;
  const start = html.indexOf(signature);
  assert.notEqual(start, -1, `${name} should exist in index.html`);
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
  const html = readFileSync(join(process.cwd(), "frontend", "index.html"), "utf8");
  const script = [
    extractFunctionSource(html, "escapeHtml"),
    extractFunctionSource(html, "renderInlineMarkdown"),
    extractFunctionSource(html, "renderMarkdown"),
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
