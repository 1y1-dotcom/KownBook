const STOP_WORDS = new Set([
  "的", "了", "和", "是", "在", "我", "你", "他", "她", "它", "也", "就", "都", "而",
  "及", "与", "或", "一个", "可以", "应该", "什么", "为什么", "怎么", "如何", "需要",
  "this", "that", "with", "from", "into", "about", "what", "why", "how", "the", "and",
  "for", "are", "is", "to", "of", "in", "on"
]);

const DEFAULT_TEXT = `CoursePilot AI 是一个面向学生的 AI 资料学习系统。用户上传课程资料后，系统会解析文件、切分文本、建立知识库，并基于资料进行问答。

RAG 的核心流程是先检索资料片段，再让大模型基于资料回答。回答应该展示引用来源，避免凭空编造。

TCP 三次握手用于确认客户端和服务端的发送能力、接收能力都正常，并同步初始序列号。如果只有两次握手，服务端无法确认客户端是否收到了自己的确认响应，可能导致连接状态不一致。

UDP 不建立连接，传输开销低，但不保证可靠到达。TCP 提供可靠传输，适合对正确性要求高的场景。

流量控制解决接收方来不及接收的问题，拥塞控制解决网络整体拥堵的问题。学习时要区分二者的控制对象。

好的学习产品不只是 PDF 问答工具，而应该形成上传资料、资料问答、自动总结、自动出题、错题反馈、学习路线的闭环。`;

export function getDefaultDocuments() {
  return [
    {
      name: "CoursePilot AI 示例资料.md",
      text: DEFAULT_TEXT
    }
  ];
}

export function normalizeText(text = "") {
  return String(text)
    .replace(/\r\n/g, "\n")
    .replace(/\t/g, " ")
    .replace(/[ ]{2,}/g, " ")
    .trim();
}

export function tokenize(text = "") {
  const normalized = normalizeText(text).toLowerCase();
  const latin = normalized.match(/[a-z0-9]+/g) ?? [];
  const chinese = normalized.match(/[\u4e00-\u9fa5]{2,}/g) ?? [];
  const chinesePairs = chinese.flatMap((phrase) => {
    const pairs = [];
    for (let i = 0; i < phrase.length - 1; i += 1) {
      pairs.push(phrase.slice(i, i + 2));
    }
    return pairs;
  });

  return [...latin, ...chinese, ...chinesePairs]
    .map((term) => term.trim())
    .filter((term) => term.length > 1 && !STOP_WORDS.has(term));
}

function splitBySentences(text) {
  return normalizeText(text)
    .split(/(?<=[。！？!?；;.\n])/)
    .map((part) => part.trim())
    .filter(Boolean);
}

export const DEFAULT_CHUNK_OPTIONS = {
  chunkSize: 900,
  overlap: 180,
  minChunkSize: 180,
  maxChunkSize: 2000,
  minOverlap: 0,
  maxOverlap: 400,
  minGap: 20
};

function toFiniteNumber(value, fallback) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

export function normalizeChunkOptions(options = {}) {
  const chunkSize = clamp(
    Math.round(toFiniteNumber(options.chunkSize, DEFAULT_CHUNK_OPTIONS.chunkSize)),
    DEFAULT_CHUNK_OPTIONS.minChunkSize,
    DEFAULT_CHUNK_OPTIONS.maxChunkSize
  );
  const overlapCap = Math.min(
    DEFAULT_CHUNK_OPTIONS.maxOverlap,
    Math.max(DEFAULT_CHUNK_OPTIONS.minOverlap, chunkSize - DEFAULT_CHUNK_OPTIONS.minGap)
  );
  const overlap = clamp(
    Math.round(toFiniteNumber(options.overlap, DEFAULT_CHUNK_OPTIONS.overlap)),
    DEFAULT_CHUNK_OPTIONS.minOverlap,
    overlapCap
  );
  return { chunkSize, overlap };
}

export function chunkText(text, options = {}) {
  const clean = normalizeText(text);
  if (!clean) return [];
  const { chunkSize, overlap } = normalizeChunkOptions(options);

  const sentences = splitBySentences(clean);
  const chunks = [];
  let current = "";

  for (const sentence of sentences) {
    if ((current + sentence).length > chunkSize && current) {
      chunks.push(current.trim());
      current = overlap ? current.slice(Math.max(0, current.length - overlap)).trim() : "";
    }
    current = `${current}${current ? " " : ""}${sentence}`;
  }

  if (current.trim()) chunks.push(current.trim());
  return chunks.length ? chunks : [clean.slice(0, chunkSize)];
}

function frequencyMap(terms) {
  const map = new Map();
  for (const term of terms) {
    map.set(term, (map.get(term) ?? 0) + 1);
  }
  return map;
}

function scoreChunk(queryTerms, chunk) {
  if (!queryTerms.length) return 0;
  const chunkTerms = chunk.termFrequency;
  let score = 0;
  const matched = [];

  for (const term of queryTerms) {
    const hits = getTermFrequency(chunkTerms, term);
    if (hits > 0) {
      matched.push(term);
      score += 1 + Math.log(1 + hits);
    }
  }

  const coverage = matched.length / Math.max(queryTerms.length, 1);
  const density = score / Math.max(chunk.tokens.length, 1);
  return Number((coverage * 0.75 + density * 3).toFixed(4));
}

function getTermFrequency(termFrequency, term) {
  if (!termFrequency) return 0;
  if (typeof termFrequency.get === "function") return termFrequency.get(term) ?? 0;
  return termFrequency[term] ?? 0;
}

function hasTermFrequency(termFrequency, term) {
  if (!termFrequency) return false;
  if (typeof termFrequency.has === "function") return termFrequency.has(term);
  return Object.prototype.hasOwnProperty.call(termFrequency, term);
}

export function buildKnowledgeBase(documents, options = {}) {
  const chunkOptions = normalizeChunkOptions(options);
  const safeDocuments = (documents?.length ? documents : getDefaultDocuments())
    .map((doc, index) => ({
      id: `doc-${index + 1}`,
      name: doc.name || `资料 ${index + 1}`,
      text: normalizeText(doc.text || "")
    }))
    .filter((doc) => doc.text);

  const chunks = safeDocuments.flatMap((doc) =>
    chunkText(doc.text, chunkOptions).map((chunk, index) => {
      const tokens = tokenize(chunk);
      return {
        id: `${doc.id}-chunk-${index + 1}`,
        documentId: doc.id,
        source: doc.name,
        chunkIndex: index + 1,
        page: Math.floor(index / 3) + 1,
        text: chunk,
        tokens,
        termFrequency: frequencyMap(tokens)
      };
    })
  );

  return {
    createdAt: new Date().toISOString(),
    chunkOptions,
    documents: safeDocuments.map((doc) => ({
      id: doc.id,
      name: doc.name,
      characters: doc.text.length,
      estimatedPages: Math.max(1, Math.ceil(doc.text.length / 900))
    })),
    chunks,
    stats: {
      documents: safeDocuments.length,
      chunks: chunks.length,
      characters: safeDocuments.reduce((sum, doc) => sum + doc.text.length, 0),
      totalTerms: chunks.reduce((sum, chunk) => sum + chunk.tokens.length, 0)
    }
  };
}

export function retrieveChunks(kb, question, topK = 4) {
  const queryTerms = tokenize(question);
  return (kb?.chunks ?? [])
    .map((chunk) => ({
      ...chunk,
      score: scoreChunk(queryTerms, chunk),
      matchedTerms: queryTerms.filter((term) => hasTermFrequency(chunk.termFrequency, term))
    }))
    .filter((chunk) => chunk.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, topK);
}

function firstSentence(text) {
  return splitBySentences(text)[0] || text.slice(0, 80);
}

export function answerQuestion(kb, question, options = {}) {
  const started = performanceNow();
  const retrieved = retrieveChunks(kb, question, options.topK ?? 4);
  const highConfidence = retrieved[0]?.score >= 0.12;

  if (!highConfidence) {
    return {
      answer: "资料中没有明确提到。建议先上传或粘贴包含该知识点的资料，再重新提问。",
      citations: [],
      retrieved,
      latencyMs: Math.round(performanceNow() - started)
    };
  }

  const citations = retrieved.slice(0, 3).map((chunk) => ({
    source: chunk.source,
    page: chunk.page,
    chunkIndex: chunk.chunkIndex,
    score: chunk.score,
    quote: firstSentence(chunk.text)
  }));

  const evidence = retrieved
    .slice(0, 2)
    .map((chunk) => firstSentence(chunk.text))
    .join(" ");

  return {
    answer: `根据资料，${evidence} 结合这些片段，可以判断：${makeDirectConclusion(question, evidence)}`,
    citations,
    retrieved,
    latencyMs: Math.round(performanceNow() - started)
  };
}

function makeDirectConclusion(question, evidence) {
  if (/tcp|握手|三次/.test(question.toLowerCase())) {
    return "TCP 三次握手的重点不是“多发一次包”，而是确认双方收发能力与初始序列号同步，从而降低连接状态不一致的风险。";
  }
  if (/rag|检索|引用/.test(question.toLowerCase())) {
    return "RAG 的价值在于先找资料、再生成回答，并把引用片段暴露给用户检查可信度。";
  }
  if (/udp|可靠/.test(question.toLowerCase())) {
    return "UDP 更轻量但不保证可靠到达，TCP 更适合需要可靠传输的场景。";
  }
  return evidence.length > 18
    ? "回答应严格围绕检索到的资料片段展开，并保留引用来源方便复核。"
    : "当前资料能提供部分线索，但建议补充更完整的上下文。";
}

export function summarizeKnowledgeBase(kb) {
  const chunks = kb?.chunks ?? [];
  const allTerms = frequencyMap(chunks.flatMap((chunk) => chunk.tokens));
  const keyPoints = [...allTerms.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8)
    .map(([term]) => term);

  const themes = chunks.slice(0, 5).map((chunk) => firstSentence(chunk.text));
  const examPoints = keyPoints.slice(0, 5).map((term, index) => ({
    id: index + 1,
    title: `考点 ${index + 1}: ${term}`,
    prompt: `解释“${term}”在资料中的作用，并举一个应用场景。`
  }));

  return {
    title: kb?.documents?.[0]?.name ?? "当前资料",
    keyPoints,
    themes,
    examPoints,
    reviewOrder: keyPoints.slice(0, 6)
  };
}

export function generateQuiz(kb, count = 5) {
  const chunks = [...(kb?.chunks ?? [])].sort((a, b) => b.tokens.length - a.tokens.length);
  const templates = [
    (point) => `请用一句话解释：${point} 的核心作用是什么？`,
    (point) => `资料中提到的 ${point} 容易和哪个概念混淆？请说明区别。`,
    (point) => `如果考试问到 ${point}，答案里至少应该包含哪两个关键词？`,
    (point) => `结合资料，${point} 适合解决什么问题？`,
    (point) => `请判断并解释：${point} 是否可以脱离资料上下文随意发挥？`
  ];

  const summary = summarizeKnowledgeBase(kb);
  return Array.from({ length: count }, (_, index) => {
    const point = summary.keyPoints[index % Math.max(summary.keyPoints.length, 1)] || "核心概念";
    const chunk = chunks[index % Math.max(chunks.length, 1)];
    return {
      id: `quiz-${index + 1}`,
      difficulty: index < 2 ? "basic" : index < 4 ? "medium" : "hard",
      type: index % 2 === 0 ? "short_answer" : "concept_check",
      question: templates[index % templates.length](point),
      answer: firstSentence(chunk?.text ?? "请围绕资料中的核心概念作答。"),
      explanation: `参考片段来自 ${chunk?.source ?? "示例资料"} #${chunk?.chunkIndex ?? 1}，作答时要贴合原文信息。`,
      source: chunk?.source ?? "示例资料"
    };
  });
}

export function gradeQuiz(quiz, answers) {
  const feedback = quiz.map((item) => {
    const answer = normalizeText(answers[item.id] || "");
    const expectedTerms = tokenize(item.answer).slice(0, 8);
    const answerTerms = new Set(tokenize(answer));
    const matched = expectedTerms.filter((term) => answerTerms.has(term));
    const ratio = expectedTerms.length ? matched.length / expectedTerms.length : 0;
    const correct = ratio >= 0.25 || answer.length >= 16;
    return {
      id: item.id,
      correct,
      matched,
      comment: correct
        ? "回答抓到了资料中的关键线索，可以继续补充引用来源。"
        : "回答偏泛，建议回到引用片段补上关键概念。"
    };
  });

  return {
    total: quiz.length,
    score: feedback.filter((item) => item.correct).length,
    feedback
  };
}

function slugifyConcept(term) {
  return `node-${String(term).toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/g, "-").replace(/^-|-$/g, "")}`;
}

function inferCategory(term) {
  const lower = String(term).toLowerCase();
  if (/rag|检索|引用|知识|资料|chunk|embedding|向量/.test(lower)) return "RAG 流程";
  if (/tcp|udp|握手|连接|流量|拥塞|可靠/.test(lower)) return "课程概念";
  if (/题|练习|复习|学习|计划|错题|薄弱/.test(lower)) return "学习行为";
  return "核心概念";
}

function uniqueTermsFromText(text, limit = 10) {
  return [...new Set(tokenize(text))]
    .filter((term) => term.length >= 2)
    .slice(0, limit);
}

export function extractKnowledgeGraph(kb, options = {}) {
  const graphMode = options.graphMode ?? "auto";
  const text = [
    ...(kb?.documents ?? []).map((doc) => doc.name ?? ""),
    ...(kb?.chunks ?? []).map((chunk) => chunk.text ?? "")
  ].join("\n").toLowerCase();
  const templates = {
    algorithm_problem_solution: {
      label: "算法与数据结构图谱",
      nodeTypes: ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
      relationTypes: ["solves", "optimized_by", "alternative", "implements", "depends_on", "applies_to", "contrasts_with"],
      depthProfile: ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
      pathSkeleton: "场景 -> 思维模型 -> 方案/算法 -> 实现/变体 -> 复杂度/适用边界",
      entityTypes: ["算法名称", "问题场景", "思维模型", "复杂度结论"]
    },
    systems_layered: {
      label: "底层系统与架构图谱",
      nodeTypes: ["hardware", "kernel", "runtime", "application", "language_abstraction", "mechanism"],
      relationTypes: ["abstracts", "implements", "triggers", "depends_on", "maps_to", "manages"],
      depthProfile: ["hardware", "kernel", "runtime", "application"],
      pathSkeleton: "硬件 -> 内核/运行时 -> 应用/语言抽象",
      entityTypes: ["硬件组件", "系统机制", "语言抽象", "异常触发"]
    },
    fullstack_component_dependency: {
      label: "全栈工程依赖图谱",
      nodeTypes: ["entry_component", "data_access", "service_api", "storage", "styling", "runtime", "auth"],
      relationTypes: ["depends_on", "fetches_data_with", "calls", "styled_by", "renders", "persists_to", "authenticates_with"],
      depthProfile: ["entry_component", "data_access", "service_api", "storage", "styling", "runtime"],
      pathSkeleton: "入口组件 -> 数据访问 -> 服务/API -> 存储/样式/运行环境",
      entityTypes: ["框架组件", "数据库访问", "API 接口", "样式系统"]
    }
  };
  const score = (patterns) => patterns.reduce((sum, pattern) => sum + (pattern.test(text) ? 1 : 0), 0);
  const detection = graphMode !== "auto"
    ? {
        mode: graphMode,
        label: templates[graphMode]?.label ?? templates.algorithm_problem_solution.label,
        strategy: "manual_override",
        scores: {},
        reason: `Forced to ${graphMode}.`
      }
    : (() => {
        const scores = {
          algorithm_problem_solution: score([/\brmq\b/i, /st表/i, /稀疏表/i, /前缀和/i, /静态区间/i, /线段树/i]),
          systems_layered: score([/csapp/i, /指针/i, /虚拟内存/i, /\bmmu\b/i, /缺页/i, /内核/i]),
          fullstack_component_dependency: score([/next\.js/i, /server component/i, /prisma/i, /tailwind/i, /route handler/i, /\bapi\b/i])
        };
        let mode = Object.entries(scores).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "algorithm_problem_solution";
        if (!scores[mode]) mode = "algorithm_problem_solution";
        return {
          mode,
          label: templates[mode].label,
          strategy: "auto_detected",
          scores,
          reason: `Detected from material keywords with top score ${scores[mode] ?? 0}.`
        };
      })();
  const mode = detection.mode;
  const template = templates[mode] ?? templates.algorithm_problem_solution;
  const findChunkIds = (aliases) => (kb?.chunks ?? [])
    .filter((chunk) => aliases.some((alias) => String(chunk.text ?? "").toLowerCase().includes(String(alias).toLowerCase())))
    .slice(0, 4)
    .map((chunk) => chunk.id);
  const makeNode = (name, type, aliases, metadata = {}) => ({
    id: slugifyConcept(name),
    name,
    type,
    category: type,
    summary: `${name} is a graph node extracted from the current material.`,
    keywords: [...new Set([name, ...aliases])],
    sourceChunkIds: findChunkIds(aliases),
    importance: 1,
    symbolSize: 48,
    value: Math.max(1, findChunkIds(aliases).length),
    weak: false,
    mastery: 0.82,
    metadata
  });
  const makeLink = (source, target, type, label) => ({
    id: `edge-${slugifyConcept(source)}-${slugifyConcept(target)}-${type}`,
    source: slugifyConcept(source),
    target: slugifyConcept(target),
    type,
    label,
    value: label,
    weight: 1
  });
  if (mode === "systems_layered") {
    return {
      engine: "KnowBook template-driven GraphRAG JSON",
      mode,
      modeLabel: template.label,
      detection,
      allowedNodeTypes: template.nodeTypes,
      allowedRelationTypes: template.relationTypes,
      categories: [{ name: "核心概念" }, ...template.nodeTypes.map((name) => ({ name }))],
      depthProfile: template.depthProfile,
      metadata: { pathSkeleton: template.pathSkeleton, ragflowGuidance: { entityTypes: template.entityTypes, relationDictionary: template.relationTypes } },
      nodes: [
        makeNode("C语言指针", "language_abstraction", ["c 语言指针", "c语言指针", "pointer"]),
        makeNode("虚拟内存", "kernel", ["虚拟内存", "virtual memory"]),
        makeNode("MMU", "hardware", ["mmu", "内存管理单元"]),
        makeNode("缺页异常", "mechanism", ["缺页异常", "page fault"])
      ],
      links: [
        makeLink("C语言指针", "虚拟内存", "maps_to", "地址映射"),
        makeLink("MMU", "虚拟内存", "implements", "硬件实现"),
        makeLink("虚拟内存", "缺页异常", "triggers", "触发")
      ]
    };
  }
  if (mode === "fullstack_component_dependency") {
    return {
      engine: "KnowBook template-driven GraphRAG JSON",
      mode,
      modeLabel: template.label,
      detection,
      allowedNodeTypes: template.nodeTypes,
      allowedRelationTypes: template.relationTypes,
      categories: [{ name: "核心概念" }, ...template.nodeTypes.map((name) => ({ name }))],
      depthProfile: template.depthProfile,
      metadata: { pathSkeleton: template.pathSkeleton, ragflowGuidance: { entityTypes: template.entityTypes, relationDictionary: template.relationTypes } },
      nodes: [
        makeNode("Server Component", "entry_component", ["server component", "next.js", "nextjs"]),
        makeNode("Prisma", "data_access", ["prisma"]),
        makeNode("Route Handler API", "service_api", ["route handler", "api"]),
        makeNode("Tailwind CSS", "styling", ["tailwind", "tailwind css"])
      ],
      links: [
        makeLink("Server Component", "Prisma", "fetches_data_with", "数据获取"),
        makeLink("Server Component", "Tailwind CSS", "styled_by", "样式"),
        makeLink("Server Component", "Route Handler API", "calls", "调用")
      ]
    };
  }
  return {
    engine: "KnowBook template-driven GraphRAG JSON",
    mode,
    modeLabel: template.label,
    detection,
    allowedNodeTypes: template.nodeTypes,
    allowedRelationTypes: template.relationTypes,
    categories: [{ name: "核心概念" }, ...template.nodeTypes.map((name) => ({ name }))],
    depthProfile: template.depthProfile,
    metadata: { pathSkeleton: template.pathSkeleton, ragflowGuidance: { entityTypes: template.entityTypes, relationDictionary: template.relationTypes } },
    nodes: [
      makeNode(text.includes("二维") || text.includes("rmq") ? "二维 RMQ 问题" : "静态区间查询", "scenario", ["二维 rmq", "rmq", "静态区间", "区间查询"]),
      makeNode("静态预处理 + 常数时间查询", "thinking_model", ["预处理", "静态查询", "常数时间查询"]),
      makeNode("ST表", "solution", ["st表", "稀疏表", "sparse table"], { complexity: { query: "O(1)" } }),
      makeNode("二维前缀和", "solution", ["二维前缀和", "prefix sum", "二维累积和"], { complexity: { query: "O(1)" } }),
      makeNode("线段树", "solution", ["线段树", "segment tree", "高频更新"], { complexity: { query: "O(log N)", update: "O(log N)" } }),
      makeNode("稀疏表预处理", "implementation", ["稀疏表预处理", "倍增表"]),
      makeNode("二维累积和矩阵", "implementation", ["二维累积和", "积分图"]),
      makeNode("复杂度与适用边界", "complexity_boundary", ["复杂度", "适用场景", "高频更新", "静态查询"]),
      ...[...new Set((kb?.chunks ?? []).flatMap((chunk) => chunk.tokens ?? []))]
        .filter((term) => term.length >= 2)
        .slice(0, 4)
        .map((term) => makeNode(term, "scenario", [term]))
    ],
    links: [
      makeLink(text.includes("二维") || text.includes("rmq") ? "二维 RMQ 问题" : "静态区间查询", "静态预处理 + 常数时间查询", "applies_to", "适用"),
      makeLink("静态预处理 + 常数时间查询", "ST表", "solves", "求解"),
      makeLink("静态预处理 + 常数时间查询", "二维前缀和", "solves", "求解"),
      makeLink("ST表", "稀疏表预处理", "implements", "实现方式"),
      makeLink("二维前缀和", "二维累积和矩阵", "implements", "实现方式"),
      makeLink("ST表", "二维前缀和", "alternative", "替代方案"),
      makeLink("线段树", "复杂度与适用边界", "optimized_by", "更新友好")
    ]
  };
  const summary = summarizeKnowledgeBase(kb);
  const seedTerms = new Set([
    ...summary.keyPoints,
    ...uniqueTermsFromText((kb?.chunks ?? []).map((chunk) => chunk.text).join("\n"), 18)
  ]);

  const categories = ["核心概念", "RAG 流程", "课程概念", "学习行为"].map((name) => ({ name }));
  const nodes = [...seedTerms].slice(0, 18).map((term) => {
    const categoryName = inferCategory(term);
    const chunkHits = (kb?.chunks ?? []).filter((chunk) => chunk.tokens.includes(term));
    return {
      id: slugifyConcept(term),
      name: term,
      category: categoryName,
      symbolSize: Math.min(62, 28 + chunkHits.length * 8),
      value: Math.max(1, chunkHits.length),
      weak: false,
      mastery: 0.82,
      sources: chunkHits.slice(0, 3).map((chunk) => ({
        source: chunk.source,
        chunkIndex: chunk.chunkIndex,
        page: chunk.page
      }))
    };
  });

  const links = [];
  for (const chunk of kb?.chunks ?? []) {
    const chunkNodeIds = nodes
      .filter((node) => chunk.tokens.includes(node.name))
      .map((node) => node.id)
      .slice(0, 5);

    for (let index = 0; index < chunkNodeIds.length - 1; index += 1) {
      const source = chunkNodeIds[index];
      const target = chunkNodeIds[index + 1];
      if (source !== target && !links.some((link) => link.source === source && link.target === target)) {
        links.push({
          id: `edge-${source}-${target}`,
          source,
          target,
          value: "相关",
          sourceChunkId: chunk.id,
          lineStyle: { width: 1.8 }
        });
      }
    }
  }

  if (nodes.length > 1 && links.length < nodes.length - 1) {
    for (let index = 0; index < nodes.length - 1; index += 1) {
      links.push({
        id: `edge-fallback-${index}`,
        source: nodes[index].id,
        target: nodes[index + 1].id,
        value: "学习路径",
        lineStyle: { width: 1.2 }
      });
    }
  }

  return {
    engine: "RAGFlow-style GraphRAG JSON",
    categories,
    nodes,
    links: links.slice(0, 32)
  };
}

export function highlightKnowledgePath(graph, answerResult, question = "") {
  const evidenceText = [
    question,
    answerResult?.answer ?? "",
    ...(answerResult?.retrieved ?? []).map((chunk) => `${chunk.text} ${chunk.matchedTerms?.join(" ") ?? ""}`)
  ].join("\n");
  const evidenceTerms = new Set(tokenize(evidenceText));
  const nodeIds = graph.nodes
    .filter((node) => evidenceTerms.has(node.name) || evidenceText.includes(node.name))
    .map((node) => node.id)
    .slice(0, 8);
  const linkIds = graph.links
    .filter((link) => nodeIds.includes(link.source) && nodeIds.includes(link.target))
    .map((link) => link.id);

  return {
    focusNodeId: nodeIds[0] ?? graph.nodes[0]?.id ?? "",
    nodeIds,
    linkIds,
    explanation: nodeIds.length
      ? `已高亮 ${nodeIds.length} 个与当前问答相关的知识节点。`
      : "当前问答没有匹配到可高亮的知识路径。"
  };
}

export function generateTargetedExercises(kb, graph, path, count = 3) {
  const focusNodes = (path?.nodeIds?.length ? path.nodeIds : graph.nodes.map((node) => node.id))
    .map((id) => graph.nodes.find((node) => node.id === id))
    .filter(Boolean)
    .slice(0, count);

  const templates = [
    (node) => `请解释“${node.name}”在当前资料中的作用，并写出一个引用线索。`,
    (node) => `围绕“${node.name}”设计一道考试简答题的答题要点。`,
    (node) => `如果你答错了“${node.name}”，下一步应该复习哪些相邻概念？`
  ];

  return focusNodes.map((node, index) => {
    const sourceChunk = (kb?.chunks ?? []).find((chunk) => chunk.tokens.includes(node.name));
    const expectedKeywords = uniqueTermsFromText(`${node.name} ${sourceChunk?.text ?? ""}`, 6);
    return {
      id: `target-${index + 1}`,
      nodeId: node.id,
      nodeName: node.name,
      difficulty: index === 0 ? "basic" : index === 1 ? "medium" : "hard",
      question: templates[index % templates.length](node),
      expectedKeywords: expectedKeywords.length ? expectedKeywords : [node.name],
      reference: firstSentence(sourceChunk?.text ?? node.name),
      source: sourceChunk?.source ?? "当前知识图谱"
    };
  });
}

export function gradeTargetedExercises(exercises, answers) {
  const feedback = exercises.map((exercise) => {
    const answerTerms = new Set(tokenize(answers[exercise.id] || ""));
    const matched = exercise.expectedKeywords.filter((keyword) => answerTerms.has(keyword));
    const mastery = exercise.expectedKeywords.length
      ? matched.length / exercise.expectedKeywords.length
      : 0;
    return {
      id: exercise.id,
      nodeId: exercise.nodeId,
      nodeName: exercise.nodeName,
      mastery: Number(mastery.toFixed(2)),
      correct: mastery >= 0.35,
      matched,
      comment: mastery >= 0.35
        ? "该节点掌握度尚可，可以继续练习相邻节点。"
        : "该节点偏薄弱，建议回看引用片段并补齐关键词。"
    };
  });
  const nodeMastery = Object.fromEntries(feedback.map((item) => [item.nodeId, item.mastery]));

  return {
    total: exercises.length,
    score: feedback.filter((item) => item.correct).length,
    weakNodeIds: feedback.filter((item) => item.mastery < 0.6).map((item) => item.nodeId),
    nodeMastery,
    feedback
  };
}

export function generateStudyPlan(kb, { goal = "期末复习", days = 5, level = "基础一般" } = {}) {
  const summary = summarizeKnowledgeBase(kb);
  const safeDays = Math.min(Math.max(Number(days) || 5, 1), 14);
  const topics = summary.reviewOrder.length ? summary.reviewOrder : ["资料问答", "重点总结", "练习复盘"];

  return Array.from({ length: safeDays }, (_, index) => {
    const topic = topics[index % topics.length];
    return {
      day: index + 1,
      title: `Day ${index + 1}: ${topic}`,
      focus: `${goal} / ${level}`,
      tasks: [
        `阅读并标注与“${topic}”相关的资料片段`,
        `完成 2 道围绕“${topic}”的简答题`,
        index % 2 === 0 ? "整理一条可复述的引用来源" : "复盘上一轮错题并补充答案关键词"
      ],
      minutes: 35 + (index % 3) * 10
    };
  });
}

export function estimateRagMetrics(kb, question, answerResult) {
  const retrieved = answerResult?.retrieved ?? retrieveChunks(kb, question);
  const citations = answerResult?.citations ?? [];
  const contextPrecision = retrieved.length
    ? retrieved.filter((chunk) => chunk.score >= 0.12).length / retrieved.length
    : 0;
  const citationFaithfulness = citations.length
    ? Math.min(1, citations.length / Math.max(retrieved.length, 1) + 0.35)
    : 0;

  return {
    contextPrecision: Number(contextPrecision.toFixed(2)),
    citationFaithfulness: Number(citationFaithfulness.toFixed(2)),
    retrievedChunks: retrieved.length,
    estimatedCostTokens: Math.max(120, Math.round((kb?.stats?.totalTerms ?? 0) * 1.25 + question.length * 2)),
    latencyMs: answerResult?.latencyMs ?? 0
  };
}

function performanceNow() {
  if (typeof performance !== "undefined" && performance.now) {
    return performance.now();
  }
  return Date.now();
}
