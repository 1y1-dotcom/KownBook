import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import {
  buildKnowledgeBase,
  answerQuestion,
  generateQuiz,
  generateTargetedExercises,
  gradeTargetedExercises,
  gradeQuiz,
  generateStudyPlan,
  highlightKnowledgePath,
  extractKnowledgeGraph,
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
  ], { chunkSize: 58, overlap: 12 });

  assert.equal(kb.documents.length, 1);
  assert.ok(kb.chunks.length > 2);
  assert.equal(kb.chunks[0].source, "计算机网络.md");
  assert.equal(kb.chunks[0].chunkIndex, 1);
  assert.ok(kb.stats.totalTerms > 0);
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
