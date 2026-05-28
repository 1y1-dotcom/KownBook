export { escapeHtml, renderInlineMarkdown, renderMarkdown, enhanceMathRendering, setMarkdownContent } from "./markdown.js";

const STOP_WORDS = new Set([
  "的", "了", "和", "是", "在", "我", "你", "他", "她", "它", "也", "就", "都", "而",
  "及", "与", "或", "一个", "可以", "应该", "什么", "为什么", "怎么", "如何", "需要",
  "this", "that", "with", "from", "into", "about", "what", "why", "how", "the", "and",
  "for", "are", "is", "to", "of", "in", "on"
]);

// 同义词映射
const SYNONYM_MAP = {
  "st表": ["st表", "稀疏表", "sparse table"],
  "线段树": ["线段树", "segment tree"],
  "前缀和": ["前缀和", "prefix sum", "二维前缀和"],
  "tcp": ["tcp", "传输控制协议"],
  "udp": ["udp", "用户数据报协议"],
  "mmu": ["mmu", "内存管理单元"],
  "rag": ["rag", "检索增强生成"],
  "llm": ["llm", "大语言模型", "大模型"],
  "虚拟内存": ["虚拟内存", "virtual memory"],
  "缺页异常": ["缺页异常", "缺页中断", "page fault"],
};
const _SYNONYM_REVERSE = {};
for (const [canonical, aliases] of Object.entries(SYNONYM_MAP)) {
  for (const alias of aliases) {
    _SYNONYM_REVERSE[alias.toLowerCase()] = canonical;
  }
}
function resolveSynonym(term) {
  return _SYNONYM_REVERSE[term.toLowerCase()] || term.toLowerCase();
}

const CORE_CONCEPT_PATTERNS = [
  ["GraphRAG", /\bgraphrag\b|知识图谱|图谱|关系抽取|实体关系/i],
  ["RAGFlow", /\bragflow\b/i],
  ["RAG", /\brag\b|检索增强|检索生成/i],
  ["chunk", /\bchunk(?:ing)?\b|分块|切块|切分/i],
  ["Markdown", /\bmarkdown\b|markdown文件/i],
  ["Book解析", /\bbook\b|书籍解析|book策略/i],
  ["General解析", /\bgeneral\b|通用解析|general策略/i],
  ["向量索引", /向量索引|embedding|嵌入|语义索引/i],
  ["倒排索引", /倒排索引|关键词索引|全文索引/i],
  ["相似度阈值", /similarity|阈值|score|top[_-]?k/i],
  ["LLM", /\bllm\b|大模型|语言模型/i],
  ["Flash", /\bflash\b|gemini.*flash/i],
  ["DeepSeek", /\bdeepseek\b/i],
  ["bit", /\bbit\b|比特|二进制位/i],
  ["位", /位(?:序号|宽|数|模式)?|符号位/i],
  ["字节", /字节|\bbyte\b/i],
  ["机器码", /机器码|machine code/i],
  ["nop", /\bnop\b/i],
  ["补码", /补码|two'?s complement/i],
  ["反码", /反码|one'?s complement/i],
  ["原码", /原码|sign magnitude/i],
  ["符号位", /符号位|sign bit/i],
  ["无符号整数", /无符号整数|unsigned/i],
  ["有符号整数", /有符号整数|signed integer/i],
  ["int", /\bint(?:eger)?\b|整数/i],
  ["float", /\bfloat\b|单精度/i],
  ["double", /\bdouble\b|双精度/i],
  ["exp", /\bexp\b|指数位|阶码/i],
  ["frac", /\bfrac\b|尾数|小数部分/i],
  ["浮点数", /浮点数|floating point/i],
  ["精度", /精度|舍入|rounding/i],
  ["溢出", /溢出|overflow/i],
  ["类型转换", /类型转换|强制转换|隐式转换|cast/i],
  ["小端序", /小端序|little[- ]?endian/i],
  ["大端序", /大端序|big[- ]?endian/i],
  ["端序", /端序|endianness/i],
  ["操作系统", /操作系统|operating system|\bos\b/i],
  ["进程", /进程|process/i],
  ["线程", /线程|thread/i],
  ["并发", /并发|concurrency|并行/i],
  ["虚拟内存", /虚拟内存|virtual memory/i],
  ["物理内存", /物理内存|physical memory/i],
  ["MMU", /\bmmu\b|内存管理单元/i],
  ["缺页异常", /缺页异常|page fault/i],
  ["系统调用", /系统调用|syscall|system call/i],
  ["用户态", /用户态|user mode|user space/i],
  ["内核", /内核|kernel/i],
  ["I/O设备", /\bi\/?o\b|输入输出|io设备|i\/o设备/i],
  ["缓存", /缓存|cache/i],
  ["memcpy", /\bmemcpy\b/i],
  ["copy_from_kernel", /\bcopy_from_kernel\b/i],
  ["KSIZE", /\bksize\b/i],
  ["TCP", /\btcp\b/i],
  ["UDP", /\budp\b/i],
  ["三次握手", /三次握手|three[- ]?way handshake/i],
  ["流量控制", /流量控制|flow control/i],
  ["拥塞控制", /拥塞控制|congestion control/i]
];

const GENERIC_CONCEPT_WORDS = new Set([
  "资料", "文档", "内容", "当前", "上传", "用户", "系统", "页面", "部分", "这里", "这个", "这些",
  "一种", "一个", "可以", "需要", "进行", "通过", "使用", "实现", "例如", "如果", "因为", "所以",
  "但是", "然后", "时候", "问题", "答案", "引用", "来源", "结果", "方法", "主要", "不同", "相关",
  "知识", "学习", "课程", "文件", "解析", "显示", "没有", "不是", "就是", "能够", "应该", "以及",
  "或者", "比较", "说明", "包括", "所有", "核心", "标签"
]);

const WEAK_CORE_CONCEPTS = new Set(["位", "bit", "符号位", "无符号整数", "有符号整数", "int", "exp", "frac", "精度"]);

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

function isCuratedCoreConcept(term) {
  const key = String(term ?? "").toLowerCase();
  return CORE_CONCEPT_PATTERNS.some(([label]) => label.toLowerCase() === key);
}

function normalizeConceptTerm(term) {
  let value = String(term ?? "")
    .replace(/^[\s"'`*_#>()[\]{}【】《》“”‘’.,，。:：;；!?！？/\\|-]+|[\s"'`*_#>()[\]{}【】《》“”‘’.,，。:：;；!?！？/\\|-]+$/g, "")
    .trim();
  if (!value) return "";
  if (/^[a-z][a-z0-9_+\-/.()#]*$/i.test(value)) {
    const canonical = {
      llm: "LLM",
      rag: "RAG",
      ragflow: "RAGFlow",
      graphrag: "GraphRAG",
      tcp: "TCP",
      udp: "UDP",
      os: "OS",
      mmu: "MMU",
      io: "I/O设备",
      bit: "bit",
      byte: "字节",
      int: "int",
      float: "float",
      double: "double",
      exp: "exp",
      frac: "frac",
      memcpy: "memcpy",
      copy_from_kernel: "copy_from_kernel",
      ksize: "KSIZE",
      nop: "nop"
    };
    value = canonical[value.toLowerCase()] ?? value;
  }
  if (value.length > 18 && /[\u4e00-\u9fa5]/.test(value)) return "";
  if (!isCuratedCoreConcept(value) && /[\u4e00-\u9fa5]/.test(value) && value.length > 8 && /(通过|用于|表示|负责|提供|解决|确认|同步|需要|完成|关注|区分|参与|限制|组成|使用|为每个|由.+组成)/.test(value)) return "";
  if (value.length <= 1 && value !== "位") return "";
  if (GENERIC_CONCEPT_WORDS.has(value) || GENERIC_CONCEPT_WORDS.has(value.toLowerCase())) return "";
  return value;
}

function uniqueConcepts(candidates, limit = 8) {
  const seen = new Set();
  const tags = [];
  for (const candidate of candidates) {
    const tag = normalizeConceptTerm(candidate);
    if (!tag) continue;
    const key = tag.toLowerCase();
    if (seen.has(key)) continue;
    const curated = isCuratedCoreConcept(tag);
    if (!curated && tags.some((existing) => existing.includes(tag) && existing.length > tag.length)) continue;
    for (let index = tags.length - 1; index >= 0; index -= 1) {
      const existing = tags[index];
      const existingCurated = isCuratedCoreConcept(existing);
      if (curated && existing.includes(tag) && existing.length > tag.length && !existingCurated) {
        seen.delete(existing.toLowerCase());
        tags.splice(index, 1);
        continue;
      }
      if (!existingCurated && tag.includes(existing) && tag.length > existing.length && curated) {
        seen.delete(existing.toLowerCase());
        tags.splice(index, 1);
      }
    }
    seen.add(key);
    tags.push(tag);
    if (tags.length >= limit) break;
  }
  return tags;
}

export function inferCoreConcepts(text = "", limit = 8, question = "") {
  const source = `${question ?? ""}\n${text ?? ""}`;
  const lower = source.toLowerCase();
  const candidates = [];
  for (const [label, pattern] of CORE_CONCEPT_PATTERNS) {
    if (pattern.test(source)) candidates.push(label);
  }
  for (const term of source.match(/\b[A-Za-z_][A-Za-z0-9_+\-/.#]{1,32}\b/g) ?? []) {
    if (!/^(http|https|www|true|false|null|undefined|markdown|course|page|chunk)$/i.test(term)) {
      candidates.push(term);
    }
  }
  const cuePatterns = [
    /(?:核心概念|关键词|标签|考点|概念|机制|算法|结构|模型|函数|接口|类型|策略|流程|问题|方法|结论)[:：是为叫]?\s*([A-Za-z0-9_+\-/.#\u4e00-\u9fa5]{2,18})/g,
    /([A-Za-z0-9_+\-/.#\u4e00-\u9fa5]{2,18})(?:是|用于|表示|负责|提供|解决|确认|同步|抽象|映射|转换|溢出|解析|检索|索引|切分)/g
  ];
  for (const pattern of cuePatterns) {
    for (const match of source.matchAll(pattern)) {
      for (const item of String(match[1] ?? "").split(/[、,，/]|和|与|及|或|vs|VS/)) candidates.push(item);
    }
  }
  for (const term of source.match(/[\u4e00-\u9fa5A-Za-z0-9_+\-/.#]*(?:系统|内存|进程|线程|缓存|索引|检索|图谱|解析|分块|切块|算法|模型|函数|接口|补码|反码|原码|端序|溢出|精度|握手|控制|调用|内核|用户态|机器码|字节|符号位|浮点数)[\u4e00-\u9fa5A-Za-z0-9_+\-/.#]*/g) ?? []) {
    candidates.push(term);
  }
  for (const term of source.match(/[\u4e00-\u9fa5]{2,8}/g) ?? []) {
    if (!GENERIC_CONCEPT_WORDS.has(term) && !/(资料|文档|内容|当前|上传|用户|系统|可以|需要)$/.test(term)) {
      candidates.push(term);
    }
  }
  return uniqueConcepts(candidates, Math.max(limit * 3, limit))
    .sort((a, b) => {
      const ai = CORE_CONCEPT_PATTERNS.findIndex(([label]) => label === a);
      const bi = CORE_CONCEPT_PATTERNS.findIndex(([label]) => label === b);
      const ap = (ai >= 0 ? ai / 100 : 999) + (WEAK_CORE_CONCEPTS.has(a) ? 40 : 0);
      const bp = (bi >= 0 ? bi / 100 : 999) + (WEAK_CORE_CONCEPTS.has(b) ? 40 : 0);
      if (ap !== bp) return ap - bp;
      const escapedA = a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").toLowerCase();
      const escapedB = b.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").toLowerCase();
      const af = (lower.match(new RegExp(escapedA, "g")) ?? []).length;
      const bf = (lower.match(new RegExp(escapedB, "g")) ?? []).length;
      return bf - af || b.length - a.length;
    })
    .slice(0, limit);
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

export const AUTO_CHUNK_PROFILE = {
  mode: "auto_semantic",
  targetMinChars: 220,
  targetMaxChars: 760,
  hardMaxChars: 1100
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

function hasManualChunkOptions(options = {}) {
  return options.chunkSize !== undefined || options.overlap !== undefined;
}

function splitBySemanticBlocks(text = "") {
  const clean = normalizeText(text);
  if (!clean) return [];
  const lines = clean.split("\n").map((line) => line.trim()).filter(Boolean);
  const blocks = [];
  let currentTitle = "";
  let current = "";

  function pushCurrent() {
    const text = current.trim();
    if (text) blocks.push({ title: currentTitle, text });
    current = "";
  }

  for (const line of lines) {
    const heading = line.match(/^(#{1,6})\s+(.+)$|^(.+)\s*[:：]$/);
    if (heading) {
      pushCurrent();
      currentTitle = (heading[2] || heading[3] || line).trim();
      continue;
    }
    if (line.length < 80 && /^(第.+章|第.+节|一、|二、|三、|四、|五、|[0-9]+[.、])/.test(line)) {
      pushCurrent();
      currentTitle = line;
      continue;
    }
    current = `${current}${current ? "\n" : ""}${line}`;
  }
  pushCurrent();

  return blocks.length ? blocks : [{ title: "", text: clean }];
}

function splitLongSemanticBlock(block) {
  const sentences = splitBySentences(block.text);
  if (!sentences.length) return [block];
  const chunks = [];
  let current = "";
  for (const sentence of sentences) {
    if ((current + sentence).length > AUTO_CHUNK_PROFILE.targetMaxChars && current.length >= AUTO_CHUNK_PROFILE.targetMinChars) {
      chunks.push({ title: block.title, text: current.trim() });
      current = "";
    }
    current = `${current}${current ? " " : ""}${sentence}`.trim();
    if (current.length >= AUTO_CHUNK_PROFILE.hardMaxChars) {
      chunks.push({ title: block.title, text: current.trim() });
      current = "";
    }
  }
  if (current) chunks.push({ title: block.title, text: current.trim() });
  return chunks;
}

export function semanticChunkText(text) {
  const blocks = splitBySemanticBlocks(text).flatMap(splitLongSemanticBlock);
  const merged = [];
  for (const block of blocks) {
    const last = merged[merged.length - 1];
    const sameTopic = !last?.title || !block.title || last.title === block.title;
    if (last && sameTopic && last.text.length < AUTO_CHUNK_PROFILE.targetMinChars && (last.text.length + block.text.length) <= AUTO_CHUNK_PROFILE.targetMaxChars) {
      last.text = `${last.text}\n${block.text}`.trim();
      if (!last.title) last.title = block.title;
    } else {
      merged.push({ ...block });
    }
  }
  return merged.map((block) => block.text).filter(Boolean);
}

export function chunkText(text, options = {}) {
  const clean = normalizeText(text);
  if (!clean) return [];
  if (!hasManualChunkOptions(options)) {
    return semanticChunkText(clean);
  }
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
  const manualChunking = hasManualChunkOptions(options);
  const chunkOptions = manualChunking ? normalizeChunkOptions(options) : { ...AUTO_CHUNK_PROFILE, semantic: true };
  const safeDocuments = (documents?.length ? documents : getDefaultDocuments())
    .map((doc, index) => ({
      id: `doc-${index + 1}`,
      name: doc.name || `资料 ${index + 1}`,
      text: normalizeText(doc.text || "")
    }))
    .filter((doc) => doc.text);

  const chunks = safeDocuments.flatMap((doc) =>
    chunkText(doc.text, manualChunking ? chunkOptions : {}).map((chunk, index) => {
      const tokens = tokenize(chunk);
      const concepts = inferCoreConcepts(chunk, 6);
      return {
        id: `${doc.id}-chunk-${index + 1}`,
        documentId: doc.id,
        source: doc.name,
        chunkIndex: index + 1,
        page: Math.floor(index / 3) + 1,
        text: chunk,
        title: concepts[0] ? `${concepts[0]} 片段` : `资料片段 ${index + 1}`,
        concepts,
        purpose: concepts.length ? `围绕 ${concepts.slice(0, 3).join("、")} 自动切出的语义检索片段。` : "从上传资料中自动切出的语义检索片段。",
        difficulty: "core",
        prerequisites: [],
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
      concepts: chunk.concepts?.length ? chunk.concepts : inferCoreConcepts(chunk.text, 6, question),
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
    quote: firstSentence(chunk.text),
    concepts: chunk.concepts?.length ? chunk.concepts : inferCoreConcepts(chunk.text, 6, question)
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
    return "TCP 三次握手的重点不是「多发一次包」，而是确认双方收发能力与初始序列号同步，从而降低连接状态不一致的风险。";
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
    prompt: `解释"${term}"在资料中的作用，并举一个应用场景。`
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
    // 同义词匹配：将答案词和期望词都映射到标准形式
    const answerCanonical = new Set([...answerTerms].map(t => resolveSynonym(t)));
    answerTerms.forEach(t => answerCanonical.add(t));
    const matched = expectedTerms.filter((term) => answerTerms.has(term) || answerCanonical.has(resolveSynonym(term)));
    const ratio = expectedTerms.length ? matched.length / expectedTerms.length : 0;
    const correct = ratio >= 0.25;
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

function _buildPhraseGraphData(kb) {
  const allText = (kb?.chunks || []).map(function(c) { return c.text; }).join(" ");
  const phrases = _extractPhrases(allText, 2, 5);
  const stopSet = new Set([...STOP_WORDS]);
  const seedPhrases = phrases
    .filter(function(p) { var phrase = p[0]; var freq = p[1]; return phrase.length >= 2 && freq >= 2 && !stopSet.has(phrase); })
    .slice(0, 20);

  const categories = [
    { name: "核心概念", itemStyle: { color: "#FF6BA8" } },
    { name: "RAG 流程", itemStyle: { color: "#5DDEC9" } },
    { name: "课程概念", itemStyle: { color: "#7C5CFF" } },
    { name: "学习行为", itemStyle: { color: "#FFCC5C" } },
    { name: "技术要点", itemStyle: { color: "#67E8F9" } }
  ];

  const nodes = seedPhrases.map(function(entry) {
    var phrase = entry[0];
    var freq = entry[1];
    var categoryName = inferCategory(phrase);
    var chunkHits = (kb?.chunks || []).filter(function(c) { return (c.text || "").includes(phrase); });
    var bestChunk = chunkHits[0];
    var summary = bestChunk ? _chunkContextSummary(bestChunk, phrase) : phrase + " 是当前资料中的知识点。";
    return {
      id: slugifyConcept(phrase),
      name: phrase,
      type: "core_concept",
      category: categoryName,
      summary: summary,
      keywords: [phrase],
      sourceChunkIds: chunkHits.slice(0, 4).map(function(c) { return c.id; }),
      symbolSize: Math.min(68, 30 + freq * 5),
      value: freq,
      importance: Math.min(1, freq / 12),
      weak: false,
      mastery: 0.8,
      sources: chunkHits.slice(0, 3).map(function(c) { return { source: c.source, chunkIndex: c.chunkIndex, page: c.page }; })
    };
  });

  var links = _buildCooccurrenceLinks(nodes, kb);

  return {
    engine: "KnowBook RAG-Phrase GraphRAG JSON",
    mode: "auto_phrase",
    modeLabel: "知识概念图谱",
    detection: { mode: "auto_phrase", strategy: "phrase_fallback", reason: "从资料中提取关键短语构建概念关系图谱。" },
    allowedNodeTypes: ["core_concept"],
    allowedRelationTypes: ["frequent_cooccur", "cooccur", "same_category", "leads_to", "depends_on", "related"],
    categories: categories,
    nodes: nodes,
    links: links
  };
}

function _buildPhraseGraph(kb) {
  return _finalizeGraph(_buildPhraseGraphData(kb), kb);
}

function _finalizeGraph(graph, kb) {
  const dynNodes = _generateDynamicNodes(kb);
  const mergedNodes = _mergeDynamicNodes(graph.nodes || [], dynNodes);
  const extraLinks = _buildDynamicLinks(mergedNodes, kb);
  const mergedLinks = [...(graph.links || []), ...extraLinks];
  return withLearningRoute({ ...graph, nodes: mergedNodes, links: mergedLinks }, kb);
}

export function extractKnowledgeGraph(kb, options = {}) {
  const graphMode = options.graphMode ?? "auto";
  const text = [
    ...(kb?.documents ?? []).map((doc) => doc.name ?? ""),
    ...(kb?.chunks ?? []).map((chunk) => chunk.text ?? "")
  ].join("\n").toLowerCase();
  const templates = {
    chapter_learning_route: {
      label: "章节化学习路线图",
      nodeTypes: ["chapter", "concept", "exam_point", "formula_or_algorithm", "external_prerequisite"],
      relationTypes: ["prerequisite_of", "belongs_to", "related_to", "easy_to_confuse_with"],
      depthProfile: ["chapter", "concept", "formula_or_algorithm", "exam_point", "external_prerequisite"],
      pathSkeleton: "章节 -> 核心概念 -> 公式/算法 -> 高频考点 -> 前置补充",
      entityTypes: ["章节标题", "核心概念", "高频考法", "公式与算法"]
    },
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
    },
    network_protocol: {
      label: "网络协议与通信图谱",
      nodeTypes: ["protocol", "mechanism", "problem", "solution", "tradeoff", "application"],
      relationTypes: ["solves", "contrasts_with", "depends_on", "extends", "optimizes", "guarantees"],
      depthProfile: ["problem", "mechanism", "protocol", "solution", "application"],
      pathSkeleton: "问题场景 -> 协议机制 -> 解决方案 -> 应用场景",
      entityTypes: ["协议名称", "通信机制", "设计取舍", "应用层协议"]
    },
    ai_rag_knowledge: {
      label: "AI与RAG知识图谱",
      nodeTypes: ["core_concept", "technique", "problem", "evaluation", "application"],
      relationTypes: ["solves", "improves", "depends_on", "evaluated_by", "applied_to", "contrasts_with"],
      depthProfile: ["problem", "core_concept", "technique", "evaluation", "application"],
      pathSkeleton: "核心问题 -> 基础概念 -> 技术方案 -> 评估方法 -> 应用场景",
      entityTypes: ["AI概念", "技术方法", "评估指标", "应用领域"]
    }
  };
  const score = (patterns) => patterns.reduce((sum, pattern) => sum + (pattern.test(text) ? 1 : 0), 0);
  const detection = graphMode !== "auto"
    ? {
        mode: graphMode,
        label: templates[graphMode]?.label ?? templates.algorithm_problem_solution.label,
        strategy: "manual_override",
        scores: {},
        reason: "Forced to " + graphMode + "."
      }
    : (() => {
        const scores = {
          network_protocol: score([/\btcp\b/i, /\budp\b/i, /\bhttp\b/i, /\bdns\b/i, /三次握手/i, /四次挥手/i, /拥塞控制/i, /流量控制/i, /传输层/i, /应用层/i, /\bip\b/i, /数据包/i, /端口/i, /套接字/i, /\bsocket\b/i]),
          algorithm_problem_solution: score([/\brmq\b/i, /st表/i, /稀疏表/i, /前缀和/i, /静态区间/i, /线段树/i, /动态规划/i, /贪心/i, /回溯/i, /图论/i, /排序算法/i, /时间复杂度/i, /空间复杂度/i]),
          systems_layered: score([/csapp/i, /指针/i, /虚拟内存/i, /\bmmu\b/i, /缺页/i, /内核/i, /操作系统/i, /进程/i, /线程/i, /死锁/i, /文件系统/i, /中断/i]),
          fullstack_component_dependency: score([/next\.js/i, /server component/i, /prisma/i, /tailwind/i, /route handler/i, /\bapi\b/i, /\breact\b/i, /\bvue\b/i, /前端/i, /后端/i, /数据库/i, /\bdocker\b/i]),
          ai_rag_knowledge: score([/\brag\b/i, /\bllm\b/i, /\bgpt\b/i, /检索增强/i, /大模型/i, /向量数据库/i, /\bembedding\b/i, /\bprompt\b/i, /生成式/i, /\btransformer\b/i, /机器学习/i, /深度学习/i, /神经网络/i, /\bchunk\b/i, /引用来源/i, /幻觉/i])
        };
        var entries = Object.entries(scores).sort(function(a, b) { return b[1] - a[1]; });
        var best = entries[0];
        var mode = best[1] > 0 ? best[0] : "auto_phrase";
        return {
          mode: mode,
          label: (templates[mode] || {}).label || "知识概念图谱",
          strategy: best[1] > 0 ? "auto_detected" : "phrase_fallback",
          scores: scores,
          reason: best[1] > 0
            ? ("从资料关键词中检测到最佳匹配：「" + (templates[mode] || {}).label + "」，得分 " + best[1])
            : "未匹配到特定领域模板，使用通用知识概念图。"
        };
      })();
  const mode = detection.mode;
  // When no template matches, skip template-based graph building entirely
  if (mode === "auto_phrase" || !templates[mode]) {
    return _buildPhraseGraph(kb);
  }
  const template = templates[mode];
  const findChunkIds = (aliases) => (kb?.chunks ?? [])
    .filter((chunk) => aliases.some((alias) => String(chunk.text ?? "").toLowerCase().includes(String(alias).toLowerCase())))
    .slice(0, 4)
    .map((chunk) => chunk.id);
  const makeNode = (name, type, aliases, metadata = {}) => {
    const ids = findChunkIds(aliases);
    const bestChunk = (kb?.chunks ?? []).find(c => ids.includes(c.id));
    const summary = bestChunk
      ? _chunkContextSummary(bestChunk, name)
      : (metadata?.description || name + " 是当前知识图谱中的节点。");
    return {
      id: slugifyConcept(name),
      name,
      type,
      category: type,
      summary,
      keywords: [...new Set([name, ...aliases])],
      sourceChunkIds: ids,
      importance: 1,
      symbolSize: 48,
      value: Math.max(1, ids.length),
      weak: false,
      mastery: 0.82,
      metadata
    };
  };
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
    return _finalizeGraph({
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
    }, kb);
  }
  if (mode === "fullstack_component_dependency") {
    return _finalizeGraph({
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
    }, kb);
  }
  // For newer template modes without hardcoded nodes, use phrase-based graph with template metadata
  if (mode === "chapter_learning_route" || mode === "network_protocol" || mode === "ai_rag_knowledge") {
    var phraseGraph = _buildPhraseGraphData(kb);
    phraseGraph.mode = mode;
    phraseGraph.modeLabel = template.label;
    phraseGraph.detection = detection;
    phraseGraph.depthProfile = template.depthProfile;
    phraseGraph.allowedNodeTypes = template.nodeTypes;
    phraseGraph.allowedRelationTypes = template.relationTypes;
    phraseGraph.categories = [{ name: "核心概念" }].concat(template.nodeTypes.map(function(name) { return { name: name }; }));
    phraseGraph.metadata = { pathSkeleton: template.pathSkeleton, ragflowGuidance: { entityTypes: template.entityTypes, relationDictionary: template.relationTypes } };
    return _finalizeGraph(phraseGraph, kb);
  }
  if (mode === "algorithm_problem_solution" && (detection.strategy === "manual_override" || (detection.scores || {})[mode] > 0)) {
    return _finalizeGraph({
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
  }, kb);
  }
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

  if (!focusNodes.length) return [];

  return focusNodes.map((node, index) => {
    const sourceChunk = (kb?.chunks ?? []).find((chunk) => chunk.tokens.includes(node.name))
      || (kb?.chunks ?? []).find((chunk) => (chunk.text || "").includes(node.name))
      || (kb?.chunks ?? [])[0];

    const chunkText = sourceChunk?.text ?? "";
    const ctxSentence = firstSentence(chunkText);
    const evidenceQuote = ctxSentence.length > 30 ? ctxSentence : chunkText.slice(0, 80);

    // Generate questions based on actual document content
    const questionTemplates = [
      function() {
        return "资料中提到「" + evidenceQuote + "」，请用自己的话解释这段内容的核心含义，并说明它在整体知识体系中的位置。";
      },
      function() {
        var neighbors = (graph.links || [])
          .filter(function(l) { return l.source === node.id || l.target === node.id; })
          .map(function(l) { return l.source === node.id ? l.target : l.source; })
          .slice(0, 3);
        var neighborNames = neighbors.map(function(id) {
          var n = graph.nodes.find(function(nd) { return nd.id === id; });
          return n ? n.name : "";
        }).filter(Boolean);
        if (neighborNames.length) {
          return "「" + node.name + "」与 " + neighborNames.join("、") + " 存在关联。请结合资料内容，分析它们之间的关系，并各举一个资料中的例子。";
        }
        return "请结合上传资料的具体内容，详细分析「" + node.name + "」的含义、应用场景和资料中给出的实例。";
      },
      function() {
        return "根据上传资料中关于「" + node.name + "」的论述，如果让你出一道考试题来考察对这个知识点的理解，你会怎么出题？请写出题目和参考答案要点（必须引用资料原文）。";
      },
      function() {
        return "资料中说「" + evidenceQuote.slice(0, 50) + "…」，你认为作者为什么这样表述？如果要补充一个反例或边界条件，你会补充什么？";
      }
    ];

    const expectedKeywords = uniqueTermsFromText(node.name + " " + chunkText.slice(0, 200), 6);

    return {
      id: "target-" + (index + 1),
      nodeId: node.id,
      nodeName: node.name,
      difficulty: index === 0 ? "basic" : index === 1 ? "medium" : "hard",
      question: questionTemplates[index % questionTemplates.length](),
      expectedKeywords: expectedKeywords.length ? expectedKeywords : [node.name],
      reference: evidenceQuote,
      source: sourceChunk?.source ?? "当前知识图谱",
      sourceChunkId: sourceChunk?.id ?? ""
    };
  });
}

export function gradeTargetedExercises(exercises, answers) {
  const feedback = exercises.map((exercise) => {
    const userAnswer = (answers[exercise.id] || "").trim();
    const answerTerms = new Set(tokenize(userAnswer));
    const answerCanonical = new Set([...answerTerms].map(t => resolveSynonym(t)));
    answerTerms.forEach(t => answerCanonical.add(t));
    const matched = exercise.expectedKeywords.filter((keyword) => answerTerms.has(keyword) || answerCanonical.has(resolveSynonym(keyword)));
    const mastery = exercise.expectedKeywords.length
      ? Math.min(1, matched.length / Math.max(1, exercise.expectedKeywords.length))
      : (userAnswer.length >= 10 ? 0.4 : 0);

    // Generate specific, actionable feedback
    var comment;
    if (!userAnswer) {
      comment = "未作答。建议回到资料中阅读关于「" + exercise.nodeName + "」的原文片段，再尝试作答。";
    } else if (mastery >= 0.7) {
      comment = "回答质量较高，覆盖了「" + matched.join("、") + "」等关键点。保持这个理解深度，可以尝试给同学讲解这个知识点以巩固。";
    } else if (mastery >= 0.4) {
      var missingKw = exercise.expectedKeywords.filter(function(k) { return !answerTerms.has(k); });
      comment = "回答部分正确，但遗漏了关键概念「" + (missingKw.slice(0, 3).join("、")) + "」。建议回看资料原文片段补充这些要点。";
    } else if (userAnswer.length >= 10) {
      comment = "回答偏离了资料核心内容。资料中相关片段是：「" + exercise.reference.slice(0, 80) + "…」，请对照原文重新组织答案。";
    } else {
      comment = "回答过于简略，请写出完整句子，并尽量使用资料中的术语和表述。";
    }

    return {
      id: exercise.id,
      nodeId: exercise.nodeId,
      nodeName: exercise.nodeName,
      mastery: Number(mastery.toFixed(2)),
      correct: mastery >= 0.35,
      matched: matched,
      comment: comment
    };
  });

  const nodeMastery = Object.fromEntries(feedback.map(function(item) { return [item.nodeId, item.mastery]; }));
  return {
    total: exercises.length,
    score: feedback.filter(function(item) { return item.correct; }).length,
    weakNodeIds: feedback.filter(function(item) { return item.mastery < 0.6; }).map(function(item) { return item.nodeId; }),
    nodeMastery: nodeMastery,
    feedback: feedback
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
        `阅读并标注与"${topic}"相关的资料片段`,
        `完成 2 道围绕"${topic}"的简答题`,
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

export function createTimer(label) {
  const start = performanceNow();
  return {
    stop() {
      const elapsed = Math.round(performanceNow() - start);
      return { label, elapsed };
    },
    label
  };
}

// ── LEARNING ROUTE ──

export function routeStep(id, title, stage, whyLearnNow, learnAfter = [], extendsTo = [], branchOptions = [], recommendedQuestions = []) {
  return { id: `route-step-${stage}-${slugifyConcept(id || title)}`, title, nodeId: id, stage, whyLearnNow, learnAfter, extendsTo, branchOptions, recommendedQuestions };
}

function _findNode(graph, preferredNames = [], preferredTypes = []) {
  const nodes = graph.nodes || [];
  for (const name of preferredNames) {
    const match = nodes.find(node => node.name === name);
    if (match) return match;
  }
  for (const type of preferredTypes) {
    const match = nodes.find(node => node.type === type);
    if (match) return match;
  }
  return nodes[0] || null;
}

function _graphNodeMap(graph) {
  return Object.fromEntries((graph.nodes || []).map(node => [node.id, node]));
}

export function buildLearningRouteFromGraph(graphData, kb) {
  const nodes = graphData?.nodes || [];
  if (!nodes.length) return { learningRoute: [], startNodes: [], branchGroups: [], progressionSummary: "" };
  const mode = graphData.mode || "algorithm_problem_solution";

  if (mode === "systems_layered") {
    return _buildSystemsRoute(graphData);
  }
  if (mode === "fullstack_component_dependency") {
    return _buildFullstackRoute(graphData);
  }
  return _buildAlgorithmRoute(graphData);
}

function _appendUniqueNodeId(items, nodeId) {
  if (nodeId && !items.includes(nodeId)) items.push(nodeId);
}

export function buildGraphRoadmap(graphData = {}) {
  const nodes = (graphData.nodes || []).filter(node => node.id);
  const nodeIds = new Set(nodes.map(node => node.id));
  const graphOrder = Object.fromEntries(nodes.map((node, index) => [node.id, index]));
  const nameToId = Object.fromEntries(nodes.filter(node => node.name).map(node => [node.name, node.id]));
  const steps = graphData.learningRoute || [];
  const routeIds = [];
  const stepByNodeId = {};
  for (const step of steps) {
    if (step.nodeId && nodeIds.has(step.nodeId)) {
      _appendUniqueNodeId(routeIds, step.nodeId);
      if (!stepByNodeId[step.nodeId]) stepByNodeId[step.nodeId] = step;
    }
  }
  const routeIndex = Object.fromEntries(routeIds.map((nodeId, index) => [nodeId, index]));
  const sortKey = (nodeId) => [
    routeIndex[nodeId] ?? 1000000,
    graphOrder[nodeId] ?? 1000000,
    String(nodeId)
  ];
  const compareNodeIds = (left, right) => {
    const a = sortKey(left);
    const b = sortKey(right);
    return a[0] - b[0] || a[1] - b[1] || a[2].localeCompare(b[2]);
  };
  const directPrerequisites = Object.fromEntries(nodes.map(node => [node.id, []]));
  const directSuccessors = Object.fromEntries(nodes.map(node => [node.id, []]));

  for (const link of graphData.links || []) {
    const source = link.source;
    const target = link.target;
    if (!nodeIds.has(source) || !nodeIds.has(target)) continue;
    if (link.type === "prerequisite_of") {
      _appendUniqueNodeId(directPrerequisites[target], source);
      _appendUniqueNodeId(directSuccessors[source], target);
    } else if (link.type === "depends_on") {
      _appendUniqueNodeId(directPrerequisites[source], target);
      _appendUniqueNodeId(directSuccessors[target], source);
    }
  }

  routeIds.forEach(function(nodeId, index) {
    if (index > 0) _appendUniqueNodeId(directPrerequisites[nodeId], routeIds[index - 1]);
    const step = stepByNodeId[nodeId] || {};
    for (const title of step.learnAfter || []) {
      const prerequisiteId = nameToId[title] || (nodeIds.has(title) ? title : null);
      if (prerequisiteId && prerequisiteId !== nodeId) {
        _appendUniqueNodeId(directPrerequisites[nodeId], prerequisiteId);
      }
    }
  });

  const routeNext = {};
  for (let index = 0; index < routeIds.length - 1; index += 1) {
    routeNext[routeIds[index]] = routeIds[index + 1];
  }

  function allPrerequisitesFor(nodeId) {
    const seen = new Set();
    function visit(currentId) {
      for (const prerequisiteId of [...(directPrerequisites[currentId] || [])].sort(compareNodeIds)) {
        if (prerequisiteId === nodeId) continue;
        if (seen.has(prerequisiteId)) continue;
        seen.add(prerequisiteId);
        visit(prerequisiteId);
      }
    }
    visit(nodeId);
    return [...seen].sort(compareNodeIds);
  }

  let sourceNodeId = "";
  const candidates = [...(graphData.startNodes || [])];
  if (routeIds.length) candidates.push(routeIds[0]);
  for (const candidate of candidates) {
    if (nodeIds.has(candidate)) {
      sourceNodeId = candidate;
      break;
    }
  }
  if (!sourceNodeId) {
    const noPrerequisiteNodes = nodes
      .map(node => node.id)
      .filter(nodeId => !(directPrerequisites[nodeId] || []).length)
      .sort(compareNodeIds);
    sourceNodeId = noPrerequisiteNodes[0] || nodes[0]?.id || "";
  }

  return {
    sourceNodeId,
    nodes: nodes.map(function(node) {
      const directIds = [...(directPrerequisites[node.id] || [])].sort(compareNodeIds);
      const successorIds = [...(directSuccessors[node.id] || [])].sort(compareNodeIds);
      return {
        nodeId: node.id,
        prerequisiteNodeIds: allPrerequisitesFor(node.id),
        directPrerequisiteNodeIds: directIds,
        nextNodeId: routeNext[node.id] || successorIds[0] || null
      };
    })
  };
}

function _buildAlgorithmRoute(graph) {
  const scenario = _findNode(graph, [], ["scenario"]);
  const thinking = _findNode(graph, ["静态预处理 + 常数时间查询"], ["thinking_model"]);
  const solutions = (graph.nodes || []).filter(node => node.type === "solution");
  const implementations = (graph.nodes || []).filter(node => node.type === "implementation");
  const complexity = _findNode(graph, ["复杂度与适用边界"], ["complexity_boundary"]);
  const prefNames = ["ST表", "二维前缀和", "线段树"];
  const orderedSols = [];
  for (const name of prefNames) {
    for (const node of solutions) {
      if (node.name === name && !orderedSols.includes(node)) orderedSols.push(node);
    }
  }
  orderedSols.push(...solutions.filter(node => !orderedSols.includes(node)));
  const primary = orderedSols[0] || null;
  const nodeMap = _graphNodeMap(graph);
  let linkedImpl = null;
  if (primary) {
    for (const link of graph.links || []) {
      if (link.source === primary.id && link.type === "implements") {
        linkedImpl = nodeMap[link.target];
        if (linkedImpl) break;
      }
    }
  }
  if (!linkedImpl && implementations.length) linkedImpl = implementations[0];

  const branchOpts = orderedSols.filter(node => node !== primary).map(node => ({
    nodeId: node.id,
    title: node.name,
    fitFor: node.name === "二维前缀和" ? "静态矩形求和或子矩阵累计查询。" : node.name === "线段树" ? "区间高频更新或需要动态修改的场景。" : "同类静态区间问题的替代解法。",
    tradeoff: node.name === "二维前缀和" ? "查询 O(1)，但频繁更新时重建代价较高。" : node.name === "线段树" ? "查询和更新都是 O(log N)，不如纯静态方案极致。" : "需要结合题目约束比较预处理成本和查询速度。",
    leadsTo: complexity ? [complexity.name] : []
  }));

  const steps = [];
  if (scenario) steps.push(routeStep(scenario.id, scenario.name, 1, "先把题目场景和输入输出目标钉住，后续选型才不会跑偏。", [], thinking ? [thinking.name] : [], [], [scenario.name + " 到底在问什么？"]));
  if (thinking) steps.push(routeStep(thinking.id, thinking.name, steps.length + 1, "这一层是解题思维模型，决定你该从预处理、动态维护还是其他方向切入。", scenario ? [scenario.name] : [], primary ? [primary.name] : [], branchOpts, ["什么时候值得用预处理换查询速度？"]));
  if (primary) steps.push(routeStep(primary.id, primary.name, steps.length + 1, "先吃透一条主方案，再回头比较替代方案，学习成本最低。", thinking ? [thinking.name] : [], linkedImpl ? [linkedImpl.name] : complexity ? [complexity.name] : [], [], [primary.name + " 的查询复杂度和适用边界是什么？"]));
  if (linkedImpl) steps.push(routeStep(linkedImpl.id, linkedImpl.name, steps.length + 1, "实现层会把抽象算法变成你真正能写出来和调试的代码结构。", primary ? [primary.name] : [], complexity ? [complexity.name] : [], [], [linkedImpl.name + " 需要哪些预处理细节？"]));
  if (complexity) steps.push(routeStep(complexity.id, complexity.name, steps.length + 1, "最后统一比较复杂度、更新代价和适用条件，才能在题目变体里做稳定选型。", linkedImpl ? [linkedImpl.name] : primary ? [primary.name] : [], [], [], ["哪些情况应该从 ST 表切换到线段树？"]));

  const startNodes = steps.length ? [steps[0].nodeId] : [];
  const branchGroups = branchOpts.length && thinking ? [{ id: "branch-" + thinking.id, anchorNodeId: thinking.id, anchorTitle: thinking.name, title: "同题多方案分支", options: branchOpts }] : [];
  return { learningRoute: steps, startNodes, branchGroups, progressionSummary: "从题目场景入手，先建立预处理思维模型，再学习主方案并比较替代方案的复杂度与更新代价。" };
}

function _buildSystemsRoute(graph) {
  const hardware = _findNode(graph, ["MMU"], ["hardware"]);
  const kernel = _findNode(graph, ["虚拟内存"], ["kernel"]);
  const pointer = _findNode(graph, ["C语言指针"], ["language_abstraction", "application"]);
  const mechanism = _findNode(graph, ["缺页异常"], ["mechanism"]);
  const branchOpts = mechanism ? [{ nodeId: mechanism.id, title: mechanism.name, fitFor: "理解地址访问在失配时是怎样被系统接住的。", tradeoff: "它解释的是触发链路，不是主抽象层级本身。", leadsTo: pointer ? [pointer.name] : [] }] : [];
  const steps = [];
  if (hardware) steps.push(routeStep(hardware.id, hardware.name, 1, "先从最底层的地址翻译硬件开始，后面的虚拟化机制才有落点。", [], kernel ? [kernel.name] : [], [], ["MMU 到底替操作系统做了哪部分地址转换？"]));
  if (kernel) steps.push(routeStep(kernel.id, kernel.name, steps.length + 1, "虚拟内存是把硬件细节抽象给进程使用的关键中层。", hardware ? [hardware.name] : [], pointer ? [pointer.name] : [], branchOpts, ["缺页异常和虚拟内存管理是怎么串起来的？"]));
  if (pointer) steps.push(routeStep(pointer.id, pointer.name, steps.length + 1, "最后回到语言层，你会知道指针为什么不是悬浮概念，而是虚拟地址抽象的上层接口。", kernel ? [kernel.name] : [], [], [], ["指针操作为什么会牵动虚拟地址空间？"]));
  const startNodes = steps.length ? [steps[0].nodeId] : [];
  const branchGroups = branchOpts.length && kernel ? [{ id: "branch-" + kernel.id, anchorNodeId: kernel.id, anchorTitle: kernel.name, title: "机制延伸", options: branchOpts }] : [];
  return { learningRoute: steps, startNodes, branchGroups, progressionSummary: "先看 MMU 这样的硬件地址翻译，再理解虚拟内存如何管理抽象，最后映射到 C 语言指针等上层概念。" };
}

function _buildFullstackRoute(graph) {
  const entry = _findNode(graph, ["Server Component"], ["entry_component"]);
  const dataAccess = _findNode(graph, ["Prisma"], ["data_access"]);
  const serviceApi = _findNode(graph, ["Route Handler API"], ["service_api"]);
  const styling = _findNode(graph, ["Tailwind CSS"], ["styling"]);
  const branchOpts = [];
  if (serviceApi) branchOpts.push({ nodeId: serviceApi.id, title: serviceApi.name, fitFor: "需要封装服务边界、统一输入输出或复用后端逻辑时。", tradeoff: "多一层接口抽象，链路更清晰但调试路径更长。", leadsTo: styling ? [styling.name] : [] });
  if (styling) branchOpts.push({ nodeId: styling.id, title: styling.name, fitFor: "界面交付阶段需要把组件语义和视觉系统绑定起来时。", tradeoff: "它不参与数据获取，但会影响组件可复用和维护成本。", leadsTo: [] });
  const steps = [];
  if (entry) steps.push(routeStep(entry.id, entry.name, 1, "先锁定页面入口组件，后面的数据流和依赖链才能顺着一个真实触发点展开。", [], dataAccess ? [dataAccess.name] : [], branchOpts, ["这个入口组件最先依赖谁来拿数据？"]));
  if (dataAccess) steps.push(routeStep(dataAccess.id, dataAccess.name, steps.length + 1, "数据访问层通常是最先影响功能正确性的依赖，先学它最容易建立全链路心智模型。", entry ? [entry.name] : [], serviceApi ? [serviceApi.name] : [], [], ["Prisma 在这条链路里负责什么边界？"]));
  if (serviceApi) steps.push(routeStep(serviceApi.id, serviceApi.name, steps.length + 1, "服务接口决定数据如何被封装和暴露，是调试请求问题的关键一层。", dataAccess ? [dataAccess.name] : [], styling ? [styling.name] : [], [], ["什么时候应该让组件直接查库，什么时候通过 API？"]));
  if (styling) steps.push(routeStep(styling.id, styling.name, steps.length + 1, "最后补上样式和展示层，把功能依赖和用户可见交互串成完整链路。", serviceApi ? [serviceApi.name] : dataAccess ? [dataAccess.name] : [], [], [], ["Tailwind 在这个组件体系里承担的是局部样式还是设计系统角色？"]));
  const startNodes = steps.length ? [steps[0].nodeId] : [];
  const branchGroups = branchOpts.length && entry ? [{ id: "branch-" + entry.id, anchorNodeId: entry.id, anchorTitle: entry.name, title: "入口组件延伸", options: branchOpts }] : [];
  return { learningRoute: steps, startNodes, branchGroups, progressionSummary: "从入口组件出发，先摸清数据访问，再沿着服务边界和样式依赖往外扩展，形成完整的工程数据流。" };
}

export function withLearningRoute(graphData, kb) {
  const route = graphData.learningRoute?.length
    ? { learningRoute: graphData.learningRoute, startNodes: graphData.startNodes || [], branchGroups: graphData.branchGroups || [], progressionSummary: graphData.progressionSummary || "" }
    : buildLearningRouteFromGraph(graphData, kb);
  const totalChunks = (kb?.chunks || []).length;
  const graphWithRoute = { ...graphData, ...route };
  return { ...graphWithRoute, roadmap: buildGraphRoadmap(graphWithRoute), contextCoverage: graphData.contextCoverage || { chunksRead: totalChunks, totalChunks, coverageRatio: totalChunks ? 1 : 0 }, contextBatches: graphData.contextBatches || Math.max(1, Math.ceil(totalChunks / 6) || 1), contextStrategy: graphData.contextStrategy || "full_batch_route_summarization" };
}


// ── SNIPPET / SUMMARY ──

export function documentFormat(name) {
  const lower = String(name || "").toLowerCase();
  if (/\.(md|markdown|mdx)$/.test(lower)) return "Markdown";
  if (/\.json$/.test(lower)) return "JSON";
  if (/\.csv$/.test(lower)) return "CSV";
  if (/\.pdf$/.test(lower)) return "PDF";
  return "Text";
}

export function documentMime(name) {
  return documentFormat(name) === "Markdown" ? "text/markdown" : "text/plain";
}

export function sentenceSnippets(kb, limit = 5) {
  return (kb?.chunks || []).flatMap(chunk => {
    const text = String(chunk.text || "");
    return text.replace(/[#>*`_\-\[\]()]/g, " ")
      .split(/(?<=[。！？!?；;.\n])/)
      .map(s => s.trim())
      .filter(Boolean);
  }).slice(0, limit);
}

export function relevantSnippets(kb, question, limit = 3) {
  const terms = [
    ...(question.toLowerCase().match(/[a-z0-9+#.-]{2,}/g) || []),
    ...(question.match(/[一-龥]{2,}/g) || [])
  ];
  const snippets = sentenceSnippets(kb, 12);
  const scored = snippets.map((snippet, index) => ({
    snippet, index,
    score: terms.reduce((sum, term) => sum + (snippet.toLowerCase().includes(term.toLowerCase()) ? 1 : 0), 0)
  }));
  const picked = scored.filter(s => s.score > 0).sort((a, b) => b.score - a.score).slice(0, limit);
  return (picked.length ? picked : scored.slice(0, limit)).map(s => s.snippet).filter(Boolean);
}

export function localCitationsFromDocuments(snippets, documents = []) {
  return snippets.map((snippet, index) => ({
    source: documents[0]?.name || "上传资料",
    page: 1,
    chunkIndex: index + 1,
    score: 0.75,
    quote: snippet.slice(0, 160)
  }));
}

export function buildSummaryFromDocuments(kb) {
  const keywords = ((kb?.chunks || []).flatMap(c => (c.tokens || []).slice(0, 3))).slice(0, 8);
  const themes = sentenceSnippets(kb, 5);
  const kwSet = [...new Set(keywords)].slice(0, 6);
  return {
    title: kb?.documents?.[0]?.name || "上传资料",
    keyPoints: kwSet,
    themes: themes,
    examPoints: kwSet.slice(0, 5).map((term, i) => ({ id: i + 1, title: "考点 " + (i + 1) + ": " + term, prompt: "解释「" + term + "」在资料中的作用，并举一个应用场景。" })),
    reviewOrder: kwSet
  };
}

// ── DYNAMIC GRAPH NODE GENERATION ──

function _extractPhrases(text, minLen, maxLen) {
  const clean = text.replace(/[#>*`_\-\[\]()\n\r]/g, " ");
  const tokens = tokenize(clean).filter(function(t) {
    return t.length >= 2 && !/^\d+$/.test(t) && t.length <= 12;
  });

  // Count individual token frequency
  var freq = new Map();
  for (var i = 0; i < tokens.length; i++) {
    var t = tokens[i];
    freq.set(t, (freq.get(t) || 0) + 1);
  }

  // Also count token bigrams (adjacent pairs) — these capture meaningful multi-word concepts
  for (var i = 0; i < tokens.length - 1; i++) {
    var bg = tokens[i] + tokens[i + 1];
    if (bg.length <= 10) {
      freq.set(bg, (freq.get(bg) || 0) + 1);
    }
  }

  // Extract longer meaningful sequences from sentences
  var sentences = clean.split(/[。！？!?；;，,\n]+/).filter(Boolean);
  for (var s = 0; s < sentences.length; s++) {
    var sent = sentences[s].trim();
    if (sent.length < 4) continue;
    // Extract CJK 3-gram and 4-gram phrases from each sentence
    var chars = [];
    for (var c = 0; c < sent.length; c++) {
      var ch = sent[c];
      if (/[一-龥a-zA-Z0-9]/.test(ch)) chars.push(ch);
    }
    for (var len = 4; len >= 2; len--) {
      for (var start = 0; start + len <= chars.length; start++) {
        var phrase = chars.slice(start, start + len).join("");
        if (phrase.length >= 2 && !/^\d+$/.test(phrase) && phrase.length <= 10) {
          freq.set(phrase, (freq.get(phrase) || 0) + 1);
        }
      }
    }
  }

  return [...freq.entries()].sort(function(a, b) { return b[1] - a[1]; });
}

function _chunkContextSummary(chunk, term) {
  const text = chunk.text || "";
  const idx = text.indexOf(term);
  if (idx < 0) return term + " 是资料中的关键概念。";
  const start = Math.max(0, idx - 12);
  const end = Math.min(text.length, idx + term.length + 60);
  let snippet = text.slice(start, end).trim();
  if (start > 0) snippet = "…" + snippet;
  if (end < text.length) snippet = snippet + "…";
  return snippet;
}

function _inferRelation(srcNode, tgtNode, sharedChunks) {
  const srcType = srcNode.category || srcNode.type || "";
  const tgtType = tgtNode.category || tgtNode.type || "";
  if (srcType === tgtType && srcType !== "核心概念") return { type: "same_category", label: "同类" };
  if (sharedChunks.length >= 2) return { type: "frequent_cooccur", label: "紧密关联" };
  if (sharedChunks.length >= 1) return { type: "cooccur", label: "关联" };
  const depthTypes = ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"];
  const srcDepth = depthTypes.indexOf(srcType);
  const tgtDepth = depthTypes.indexOf(tgtType);
  if (srcDepth >= 0 && tgtDepth >= 0) {
    if (tgtDepth > srcDepth) return { type: "leads_to", label: "递进" };
    if (tgtDepth < srcDepth) return { type: "depends_on", label: "依赖" };
  }
  return { type: "related", label: "相关" };
}

function _templateDefaultNodeNames() {
  return new Set([
    "静态区间查询", "二维 RMQ 问题", "静态预处理 + 常数时间查询", "ST表", "二维前缀和", "线段树",
    "稀疏表预处理", "二维累积和矩阵", "复杂度与适用边界",
    "C语言指针", "虚拟内存", "MMU", "缺页异常",
    "Server Component", "Prisma", "Route Handler API", "Tailwind CSS"
  ].map(s => s.toLowerCase()));
}

function _generateDynamicNodes(kb) {
  const allText = (kb?.chunks || []).map(c => c.text).join(" ");
  const phrases = _extractPhrases(allText, 2, 5);
  const templateNames = _templateDefaultNodeNames();
  const stopSet = new Set([...STOP_WORDS]);
  const conceptEntries = [];
  const conceptSeen = new Set();
  for (const chunk of kb?.chunks || []) {
    const concepts = chunk.concepts?.length ? chunk.concepts : inferCoreConcepts(chunk.text, 6);
    for (const concept of concepts) {
      const key = String(concept).toLowerCase();
      if (!concept || conceptSeen.has(key) || templateNames.has(key)) continue;
      conceptSeen.add(key);
      conceptEntries.push([concept, 3]);
    }
  }

  return [...conceptEntries, ...phrases]
    .filter(([phrase, freq]) => {
      if (phrase.length < 2 || freq < 2) return false;
      if (templateNames.has(phrase.toLowerCase())) return false;
      if (stopSet.has(phrase)) return false;
      return true;
    })
    .slice(0, 12)
    .map(([phrase, freq]) => {
      const chunkHits = (kb?.chunks || []).filter(c => (c.text || "").includes(phrase));
      const bestChunk = chunkHits[0];
      const summary = bestChunk ? _chunkContextSummary(bestChunk, phrase) : phrase + " 是当前资料中的知识点。";
      return {
        id: slugifyConcept(phrase),
        name: phrase,
        type: "core_concept",
        category: inferCategory(phrase),
        summary: summary,
        keywords: [phrase],
        sourceChunkIds: chunkHits.slice(0, 4).map(c => c.id),
        importance: Math.min(1, freq / 10),
        symbolSize: Math.min(64, 30 + freq * 4),
        value: freq,
        weak: false,
        mastery: 0.75
      };
    });
}

function _mergeDynamicNodes(existingNodes, dynamicNodes) {
  const existingIds = new Set(existingNodes.map(n => n.id));
  return [...existingNodes, ...dynamicNodes.filter(n => !existingIds.has(n.id))];
}

/**
 * 从节点共现关系构建图谱链接，包含三级 fallback：
 * 1. chunk 内共现链接
 * 2. 同类别链接
 * 3. 链式兜底链接
 */
function _buildCooccurrenceLinks(nodes, kb) {
  const links = [];
  const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]));
  const linkSet = new Set();

  for (const chunk of kb?.chunks || []) {
    const chunkNodes = nodes.filter(n => (chunk.text || "").includes(n.name));
    const chunkIds = chunkNodes.map(n => n.id).slice(0, 6);
    for (let i = 0; i < chunkIds.length; i++) {
      for (let j = i + 1; j < Math.min(i + 3, chunkIds.length); j++) {
        const srcId = chunkIds[i];
        const tgtId = chunkIds[j];
        if (srcId === tgtId) continue;
        const key = srcId + "|" + tgtId;
        if (linkSet.has(key)) continue;
        linkSet.add(key);
        const rel = _inferRelation(nodeMap[srcId], nodeMap[tgtId], [chunk]);
        links.push({
          id: "edge-" + srcId + "-" + tgtId,
          source: srcId, target: tgtId,
          type: rel.type, label: rel.label, value: rel.label,
          weight: rel.type === "frequent_cooccur" ? 2 : 1,
          sourceChunkId: chunk.id
        });
      }
    }
  }

  if (links.length < Math.max(2, nodes.length - 1)) {
    const byCategory = {};
    for (const node of nodes) {
      const cat = node.category || "核心概念";
      if (!byCategory[cat]) byCategory[cat] = [];
      byCategory[cat].push(node);
    }
    for (const cat of Object.keys(byCategory)) {
      const catNodes = byCategory[cat];
      for (let i = 0; i < catNodes.length - 1; i++) {
        const key = catNodes[i].id + "|" + catNodes[i + 1].id;
        if (!linkSet.has(key)) {
          linkSet.add(key);
          links.push({
            id: "edge-cat-" + catNodes[i].id + "-" + catNodes[i + 1].id,
            source: catNodes[i].id, target: catNodes[i + 1].id,
            type: "same_category", label: "同类概念", value: "同类概念", weight: 1
          });
        }
      }
    }
  }

  if (links.length < nodes.length - 1) {
    for (let i = 0; i < nodes.length - 1; i++) {
      const key = nodes[i].id + "|" + nodes[i + 1].id;
      if (!linkSet.has(key)) {
        linkSet.add(key);
        links.push({
          id: "edge-chain-" + i,
          source: nodes[i].id, target: nodes[i + 1].id,
          type: "related", label: "知识链", value: "知识链", weight: 1
        });
      }
    }
  }

  return links.slice(0, 40);
}

function _buildDynamicLinks(nodes, kb) {
  return _buildCooccurrenceLinks(nodes, kb);
}
