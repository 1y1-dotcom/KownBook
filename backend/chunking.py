import math
import re
from collections import Counter


DEFAULT_TEXT = """
CoursePilot AI 是一个面向学生的 AI 资料学习系统。用户上传课程资料后，系统会解析文件、切分文本、建立知识库，并基于资料进行问答。
RAG 的核心流程是先检索资料片段，再让大模型基于资料回答。回答应该展示引用来源，避免凭空编造。
TCP 三次握手用于确认客户端和服务端的发送能力、接收能力都正常，并同步初始序列号。如果只有两次握手，服务端无法确认客户端是否收到了自己的确认响应，可能导致连接状态不一致。
RAGFlow 风格流程包含上传课程资料、解析 chunk、抽取知识点和关系、返回答案引用、展示知识图谱。
DeepTutor 风格辅导强调 Chat、Quiz、Visualize、Memory 在同一学习上下文中协作，根据答题结果更新薄弱节点。
"""


STOP_WORDS = {"的", "了", "和", "是", "在", "可以", "应该", "什么", "为什么", "怎么", "如何", "一个", "进行", "以及", "或者"}
DEFAULT_CHUNK_OPTIONS = {
    "chunk_size": 900,
    "overlap": 180,
    "min_chunk_size": 180,
    "max_chunk_size": 2000,
    "min_overlap": 0,
    "max_overlap": 400,
    "min_gap": 20,
}
AUTO_CHUNK_PROFILE = {
    "mode": "auto_semantic",
    "target_min_chars": 220,
    "target_max_chars": 760,
    "hard_max_chars": 1100,
}

# 同义词映射：key 为标准形式，value 为等价表述集合
SYNONYM_MAP = {
    "st表": {"st表", "稀疏表", "sparse table", "sparse-table"},
    "线段树": {"线段树", "segment tree", "segment-tree"},
    "前缀和": {"前缀和", "prefix sum", "prefix-sum", "二维前缀和", "二维累积和"},
    "tcp": {"tcp", "传输控制协议"},
    "udp": {"udp", "用户数据报协议"},
    "mmu": {"mmu", "内存管理单元", "存储管理单元"},
    "rag": {"rag", "检索增强生成", "retrieval augmented generation"},
    "llm": {"llm", "大语言模型", "大模型", "large language model"},
    "虚拟内存": {"虚拟内存", "virtual memory"},
    "缺页异常": {"缺页异常", "缺页中断", "page fault"},
    "拥塞控制": {"拥塞控制", "congestion control"},
    "流量控制": {"流量控制", "flow control"},
    "动态规划": {"动态规划", "dp", "dynamic programming"},
    "贪心": {"贪心", "贪心算法", "greedy"},
}

# 反向映射：从任意等价表述映射到标准形式
_SYNONYM_REVERSE = {}
for _canonical, _aliases in SYNONYM_MAP.items():
    for _alias in _aliases:
        _SYNONYM_REVERSE[_alias.lower()] = _canonical


def resolve_synonym(term):
    """将 term 映射到其标准同义词形式，无映射则返回原 term。"""
    return _SYNONYM_REVERSE.get(term.lower(), term.lower())


def normalize_text(text):
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n")).strip()


def _extract_chinese_terms(text):
    """从中文文本中提取有意义的词语，避免简单 bigram 碎片化。

    策略：
    1. 先用正则提取连续中文序列（≥2字）
    2. 对每个序列提取 2~4 字的子串，但只保留高频或已知词
    3. 同时保留完整序列本身
    """
    phrases = re.findall(r"[一-龥]{2,}", text)
    # 直接保留完整短语（如"线段树""三次握手"）
    terms = list(phrases)
    # 提取 2~4 字子串用于覆盖部分匹配
    for phrase in phrases:
        if len(phrase) <= 4:
            continue
        for length in (4, 3, 2):
            for i in range(len(phrase) - length + 1):
                sub = phrase[i:i + length]
                if sub not in STOP_WORDS:
                    terms.append(sub)
    return terms


def tokenize(text):
    text = normalize_text(text).lower()
    latin = re.findall(r"[a-z0-9]+", text)
    chinese_terms = _extract_chinese_terms(text)
    seen = set()
    result = []
    for term in [*latin, *chinese_terms]:
        if len(term) > 1 and term not in STOP_WORDS and term not in seen:
            seen.add(term)
            result.append(term)
    return result


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def normalize_chunk_options(chunk_size=None, overlap=None):
    chunk_size = clamp(
        int(chunk_size) if str(chunk_size or "").strip() else DEFAULT_CHUNK_OPTIONS["chunk_size"],
        DEFAULT_CHUNK_OPTIONS["min_chunk_size"],
        DEFAULT_CHUNK_OPTIONS["max_chunk_size"],
    )
    overlap_cap = min(
        DEFAULT_CHUNK_OPTIONS["max_overlap"],
        max(DEFAULT_CHUNK_OPTIONS["min_overlap"], chunk_size - DEFAULT_CHUNK_OPTIONS["min_gap"]),
    )
    overlap = clamp(
        int(overlap) if str(overlap or "").strip() else DEFAULT_CHUNK_OPTIONS["overlap"],
        DEFAULT_CHUNK_OPTIONS["min_overlap"],
        overlap_cap,
    )
    return {"chunk_size": chunk_size, "overlap": overlap}


def _split_semantic_blocks(text):
    clean = normalize_text(text)
    if not clean:
        return []
    blocks = []
    current_title = ""
    current_lines = []

    def push_current():
        nonlocal current_lines
        block_text = "\n".join(current_lines).strip()
        if block_text:
            blocks.append({"title": current_title, "text": block_text})
        current_lines = []

    for raw_line in clean.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        list_heading = re.match(r"^(第.+[章节]|[一二三四五六七八九十]+、|[0-9]+[.、]).{0,60}$", line)
        colon_heading = len(line) <= 80 and re.search(r"[:：]$", line)
        if heading or list_heading or colon_heading:
            push_current()
            current_title = (heading.group(2) if heading else line).strip()
            continue
        current_lines.append(line)
    push_current()
    return blocks or [{"title": "", "text": clean}]


def _split_long_semantic_block(block):
    sentences = [item.strip() for item in re.split(r"(?<=[。！？!?；;.\n])", block.get("text", "")) if item.strip()]
    if not sentences:
        return [block]
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current + sentence) > AUTO_CHUNK_PROFILE["target_max_chars"] and len(current) >= AUTO_CHUNK_PROFILE["target_min_chars"]:
            chunks.append({"title": block.get("title", ""), "text": current.strip()})
            current = ""
        current = f"{current} {sentence}".strip()
        if len(current) >= AUTO_CHUNK_PROFILE["hard_max_chars"]:
            chunks.append({"title": block.get("title", ""), "text": current.strip()})
            current = ""
    if current:
        chunks.append({"title": block.get("title", ""), "text": current.strip()})
    return chunks


def semantic_chunk_text(text):
    blocks = []
    for block in _split_semantic_blocks(text):
        blocks.extend(_split_long_semantic_block(block))
    merged = []
    for block in blocks:
        same_topic = not merged or not merged[-1].get("title") or not block.get("title") or merged[-1].get("title") == block.get("title")
        if (
            merged
            and same_topic
            and len(merged[-1]["text"]) < AUTO_CHUNK_PROFILE["target_min_chars"]
            and len(merged[-1]["text"] + block["text"]) <= AUTO_CHUNK_PROFILE["target_max_chars"]
        ):
            merged[-1]["text"] = f"{merged[-1]['text']}\n{block['text']}".strip()
            if not merged[-1].get("title"):
                merged[-1]["title"] = block.get("title", "")
        else:
            merged.append(dict(block))
    return [block["text"] for block in merged if block.get("text")] or [normalize_text(text)]


def chunk_text(text, chunk_size=None, overlap=None):
    if chunk_size is None and overlap is None:
        return semantic_chunk_text(text)
    options = normalize_chunk_options(chunk_size=chunk_size, overlap=overlap)
    chunk_size = options["chunk_size"]
    overlap = options["overlap"]
    sentences = [item.strip() for item in re.split(r"(?<=[。！？!?；;.\n])", normalize_text(text)) if item.strip()]
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current + sentence) > chunk_size and current:
            chunks.append(current.strip())
            current = current[max(0, len(current) - overlap):].strip() if overlap else ""
        current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks or [normalize_text(text)]


def _build_inverted_index(chunks):
    """构建倒排索引：term -> set(chunk_id)。"""
    index = {}
    for chunk in chunks:
        for term in set(chunk.get("tokens", [])):
            index.setdefault(term, set()).add(chunk["id"])
    return index


def _compute_idf(chunks, inverted_index):
    """计算每个 term 的 IDF 值。"""
    n = max(1, len(chunks))
    return {term: math.log(n / (1 + len(chunk_ids))) for term, chunk_ids in inverted_index.items()}


def build_knowledge_base(documents=None, chunk_size=None, overlap=None):
    manual_chunking = chunk_size is not None or overlap is not None
    options = normalize_chunk_options(chunk_size=chunk_size, overlap=overlap) if manual_chunking else None
    documents = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {"id": f"doc-{index + 1}", "name": doc.get("name") or f"资料 {index + 1}", "text": normalize_text(doc.get("text", ""))}
        for index, doc in enumerate(documents)
        if normalize_text(doc.get("text", ""))
    ]
    if not normalized_docs:
        normalized_docs = [{"id": "doc-1", "name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]

    chunks = []
    global_offset = 0
    for doc in normalized_docs:
        doc_chunks = chunk_text(
            doc["text"],
            chunk_size=options["chunk_size"] if options else None,
            overlap=options["overlap"] if options else None,
        )
        for index, text in enumerate(doc_chunks):
            tokens = tokenize(text)
            chunks.append({
                "id": f"{doc['id']}-chunk-{index + 1}",
                "title": f"{doc['name']} - 片段 {index + 1}",
                "documentId": doc["id"],
                "source": doc["name"],
                "page": global_offset + index + 1,
                "chunkIndex": index + 1,
                "text": text,
                "tokens": tokens,
                "concepts": [],
                "purpose": "从上传资料中自动切出的语义检索片段。",
                "difficulty": "",
                "termFrequency": dict(Counter(tokens)),
            })
        global_offset += len(doc_chunks)

    inverted_index = _build_inverted_index(chunks)
    idf = _compute_idf(chunks, inverted_index)

    return {
        "documents": [{"id": doc["id"], "name": doc["name"], "characters": len(doc["text"])} for doc in normalized_docs],
        "chunks": chunks,
        "chunkOptions": (
            {"chunkSize": options["chunk_size"], "overlap": options["overlap"]}
            if options
            else {"mode": AUTO_CHUNK_PROFILE["mode"], "semantic": True}
        ),
        "invertedIndex": {term: list(ids) for term, ids in inverted_index.items()},
        "idf": idf,
        "stats": {
            "documents": len(normalized_docs),
            "chunks": len(chunks),
            "characters": sum(len(doc["text"]) for doc in normalized_docs),
            "totalTerms": sum(len(chunk["tokens"]) for chunk in chunks),
        },
    }


def build_semantic_knowledge_base(documents=None, semantic_chunks=None, chunk_options=None):
    documents = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {"id": f"doc-{index + 1}", "name": doc.get("name") or f"资料 {index + 1}", "text": normalize_text(doc.get("text", ""))}
        for index, doc in enumerate(documents)
        if normalize_text(doc.get("text", ""))
    ]
    if not normalized_docs:
        normalized_docs = [{"id": "doc-1", "name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]

    chunks = []
    for index, chunk in enumerate(semantic_chunks or [], 1):
        text = normalize_text(chunk.get("text", ""))
        if not text:
            continue
        title = chunk.get("title") or f"语义片段 {index}"
        concepts = chunk.get("concepts") or []
        source_spans = chunk.get("sourceSpans") or []
        source_name = (
            source_spans[0].get("source")
            if source_spans and isinstance(source_spans[0], dict) and source_spans[0].get("source")
            else (normalized_docs[0]["name"] if normalized_docs else "上传资料")
        )
        tokens = tokenize(" ".join([title, text, *[str(item) for item in concepts]]))
        chunks.append({
            "id": chunk.get("id") or f"ai-chunk-{index}",
            "documentId": chunk.get("documentId") or (normalized_docs[0]["id"] if normalized_docs else "doc-1"),
            "source": source_name,
            "chunkIndex": index,
            "page": chunk.get("page") or index,
            "title": title,
            "concepts": concepts,
            "text": text,
            "purpose": chunk.get("purpose") or "",
            "prerequisites": chunk.get("prerequisites") or [],
            "difficulty": chunk.get("difficulty") or "core",
            "sourceSpans": source_spans,
            "tokens": tokens,
            "termFrequency": dict(Counter(tokens)),
        })

    if not chunks:
        return build_knowledge_base(documents, **(chunk_options or {}))

    inverted_index = _build_inverted_index(chunks)
    idf = _compute_idf(chunks, inverted_index)

    return {
        "documents": [{"id": doc["id"], "name": doc["name"], "characters": len(doc["text"])} for doc in normalized_docs],
        "chunks": chunks,
        "chunkOptions": {
            **(
                {
                    "chunkSize": (chunk_options or {}).get("chunk_size"),
                    "overlap": (chunk_options or {}).get("overlap"),
                }
                if (chunk_options or {}).get("chunk_size") is not None or (chunk_options or {}).get("overlap") is not None
                else {"mode": AUTO_CHUNK_PROFILE["mode"]}
            ),
            "semantic": True,
        },
        "invertedIndex": {term: list(ids) for term, ids in inverted_index.items()},
        "idf": idf,
        "stats": {
            "documents": len(normalized_docs),
            "chunks": len(chunks),
            "characters": sum(len(doc["text"]) for doc in normalized_docs),
            "totalTerms": sum(len(chunk["tokens"]) for chunk in chunks),
        },
    }


def retrieve_chunks(kb, question, top_k=4):
    query_terms = tokenize(question)
    if not query_terms:
        return []

    # 使用同义词扩展查询词
    expanded_terms = set()
    for term in query_terms:
        expanded_terms.add(term)
        expanded_terms.add(resolve_synonym(term))
    expanded_terms = list(expanded_terms)

    idf = kb.get("idf", {})
    inverted_index = kb.get("invertedIndex", {})

    # 通过倒排索引快速定位候选 chunk，避免全量遍历
    candidate_ids = set()
    for term in expanded_terms:
        if term in inverted_index:
            candidate_ids.update(inverted_index[term])
        # 也检查同义词形式
        canonical = resolve_synonym(term)
        if canonical in inverted_index:
            candidate_ids.update(inverted_index[canonical])

    chunk_by_id = {chunk["id"]: chunk for chunk in kb.get("chunks", [])}
    candidates = [chunk_by_id[cid] for cid in candidate_ids if cid in chunk_by_id]

    # 如果倒排索引未命中，回退到全量遍历
    if not candidates:
        candidates = kb.get("chunks", [])

    scored = []
    for chunk in candidates:
        matched = []
        tf_score = 0
        for term in query_terms:
            hits = chunk["termFrequency"].get(term, 0)
            # 也检查同义词
            if not hits:
                canonical = resolve_synonym(term)
                if canonical != term:
                    hits = chunk["termFrequency"].get(canonical, 0)
            if hits > 0:
                matched.append(term)
                idf_weight = idf.get(term, idf.get(resolve_synonym(term), 1.0))
                tf_score += (1 + math.log(1 + hits)) * max(0.3, idf_weight)

        coverage = len(matched) / max(1, len(query_terms))
        density = tf_score / max(1, len(chunk["tokens"]))
        final_score = round(coverage * 0.75 + density * 3, 4)

        if final_score > 0:
            item = {k: v for k, v in chunk.items() if k != "termFrequency"}
            item["score"] = final_score
            item["matchedTerms"] = matched
            scored.append(item)

    return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]


def answer_question(kb, question):
    retrieved = retrieve_chunks(kb, question)
    if not retrieved or retrieved[0]["score"] < 0.12:
        return {"answer": "资料中没有明确提到。", "citations": [], "retrieved": retrieved}
    citations = [
        {
            "source": chunk["source"],
            "page": chunk["page"],
            "chunkIndex": chunk["chunkIndex"],
            "score": chunk["score"],
            "quote": chunk["text"][:100],
        }
        for chunk in retrieved[:3]
    ]
    evidence = " ".join(chunk["text"][:120] for chunk in retrieved[:2])
    return {
        "answer": f"根据资料，{evidence} 因此回答应围绕检索片段展开，并保留引用来源。",
        "citations": citations,
        "retrieved": retrieved,
    }
