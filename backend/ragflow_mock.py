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


STOP_WORDS = {
    "的", "了", "和", "是", "在", "可以", "应该", "什么", "为什么", "怎么", "如何",
    "请问", "请", "一下", "一下子", "吗", "呢", "呀", "啊", "一个", "一种",
}
GENERIC_CONCEPT_WORDS = STOP_WORDS | {
    "资料", "文档", "内容", "当前", "上传", "用户", "系统", "页面", "部分", "这里", "这个", "这些",
    "进行", "通过", "使用", "实现", "例如", "如果", "因为", "所以", "但是", "然后", "时候",
    "问题", "答案", "引用", "来源", "结果", "方法", "主要", "不同", "相关", "知识", "学习",
    "课程", "文件", "解析", "显示", "没有", "不是", "就是", "能够", "以及", "或者", "比较",
    "说明", "包括", "所有", "核心", "标签",
}
CORE_CONCEPT_PATTERNS = [
    ("GraphRAG", re.compile(r"\bgraphrag\b|知识图谱|图谱|关系抽取|实体关系", re.I)),
    ("RAGFlow", re.compile(r"\bragflow\b", re.I)),
    ("RAG", re.compile(r"\brag\b|检索增强|检索生成", re.I)),
    ("chunk", re.compile(r"\bchunk(?:ing)?\b|分块|切块|切分", re.I)),
    ("Markdown", re.compile(r"\bmarkdown\b|markdown文件", re.I)),
    ("Book解析", re.compile(r"\bbook\b|书籍解析|book策略", re.I)),
    ("General解析", re.compile(r"\bgeneral\b|通用解析|general策略", re.I)),
    ("向量索引", re.compile(r"向量索引|embedding|嵌入|语义索引", re.I)),
    ("倒排索引", re.compile(r"倒排索引|关键词索引|全文索引", re.I)),
    ("相似度阈值", re.compile(r"similarity|阈值|score|top[_-]?k", re.I)),
    ("LLM", re.compile(r"\bllm\b|大模型|语言模型", re.I)),
    ("Flash", re.compile(r"\bflash\b|gemini.*flash", re.I)),
    ("DeepSeek", re.compile(r"\bdeepseek\b", re.I)),
    ("bit", re.compile(r"\bbit\b|比特|二进制位", re.I)),
    ("位", re.compile(r"位(?:序号|宽|数|模式)?|符号位", re.I)),
    ("字节", re.compile(r"字节|\bbyte\b", re.I)),
    ("机器码", re.compile(r"机器码|machine code", re.I)),
    ("nop", re.compile(r"\bnop\b", re.I)),
    ("补码", re.compile(r"补码|two'?s complement", re.I)),
    ("反码", re.compile(r"反码|one'?s complement", re.I)),
    ("原码", re.compile(r"原码|sign magnitude", re.I)),
    ("符号位", re.compile(r"符号位|sign bit", re.I)),
    ("无符号整数", re.compile(r"无符号整数|unsigned", re.I)),
    ("有符号整数", re.compile(r"有符号整数|signed integer", re.I)),
    ("int", re.compile(r"\bint(?:eger)?\b|整数", re.I)),
    ("float", re.compile(r"\bfloat\b|单精度", re.I)),
    ("double", re.compile(r"\bdouble\b|双精度", re.I)),
    ("exp", re.compile(r"\bexp\b|指数位|阶码", re.I)),
    ("frac", re.compile(r"\bfrac\b|尾数|小数部分", re.I)),
    ("浮点数", re.compile(r"浮点数|floating point", re.I)),
    ("精度", re.compile(r"精度|舍入|rounding", re.I)),
    ("溢出", re.compile(r"溢出|overflow", re.I)),
    ("类型转换", re.compile(r"类型转换|强制转换|隐式转换|cast", re.I)),
    ("小端序", re.compile(r"小端序|little[- ]?endian", re.I)),
    ("大端序", re.compile(r"大端序|big[- ]?endian", re.I)),
    ("端序", re.compile(r"端序|endianness", re.I)),
    ("操作系统", re.compile(r"操作系统|operating system|\bos\b", re.I)),
    ("进程", re.compile(r"进程|process", re.I)),
    ("线程", re.compile(r"线程|thread", re.I)),
    ("并发", re.compile(r"并发|concurrency|并行", re.I)),
    ("虚拟内存", re.compile(r"虚拟内存|virtual memory", re.I)),
    ("物理内存", re.compile(r"物理内存|physical memory", re.I)),
    ("MMU", re.compile(r"\bmmu\b|内存管理单元", re.I)),
    ("缺页异常", re.compile(r"缺页异常|page fault", re.I)),
    ("系统调用", re.compile(r"系统调用|syscall|system call", re.I)),
    ("用户态", re.compile(r"用户态|user mode|user space", re.I)),
    ("内核", re.compile(r"内核|kernel", re.I)),
    ("I/O设备", re.compile(r"\bi/?o\b|输入输出|io设备|i/o设备", re.I)),
    ("缓存", re.compile(r"缓存|cache", re.I)),
    ("memcpy", re.compile(r"\bmemcpy\b", re.I)),
    ("copy_from_kernel", re.compile(r"\bcopy_from_kernel\b", re.I)),
    ("KSIZE", re.compile(r"\bksize\b", re.I)),
    ("TCP", re.compile(r"\btcp\b", re.I)),
    ("UDP", re.compile(r"\budp\b", re.I)),
    ("三次握手", re.compile(r"三次握手|three[- ]?way handshake", re.I)),
    ("流量控制", re.compile(r"流量控制|flow control", re.I)),
    ("拥塞控制", re.compile(r"拥塞控制|congestion control", re.I)),
]
WEAK_CORE_CONCEPTS = {"位", "bit", "符号位", "无符号整数", "有符号整数", "int", "exp", "frac", "精度"}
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


def normalize_text(text):
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n")).strip()


def tokenize(text):
    text = normalize_text(text).lower()
    latin = re.findall(r"[a-z0-9][a-z0-9_\-/.+]*", text)
    chinese_phrases = re.findall(r"[\u4e00-\u9fa5]{2,}", text)
    chinese_ngrams = []
    for phrase in chinese_phrases:
        max_size = min(4, len(phrase))
        for size in range(2, max_size + 1):
            chinese_ngrams.extend(phrase[index:index + size] for index in range(0, len(phrase) - size + 1))
        chinese_ngrams.append(phrase)
    tokens = []
    for term in [*latin, *chinese_phrases, *chinese_ngrams]:
        cleaned = term.strip()
        if len(cleaned) <= 1:
            continue
        if cleaned.startswith(("为什么", "怎么", "如何", "请问")) and len(cleaned) > 2:
            cleaned = cleaned[2:]
        if cleaned and cleaned not in STOP_WORDS:
            tokens.append(cleaned)
    return list(dict.fromkeys(tokens))


def _is_curated_concept(term):
    key = str(term or "").lower()
    return any(label.lower() == key for label, _pattern in CORE_CONCEPT_PATTERNS)


def _normalize_concept_term(term):
    value = re.sub(
        r"""^[\s"'`*_#>()[\]{}【】《》“”‘’.,，。:：;；!?！？/\\|-]+|[\s"'`*_#>()[\]{}【】《》“”‘’.,，。:：;；!?！？/\\|-]+$""",
        "",
        str(term or ""),
    ).strip()
    if not value:
        return ""
    canonical = {
        "llm": "LLM",
        "rag": "RAG",
        "ragflow": "RAGFlow",
        "graphrag": "GraphRAG",
        "tcp": "TCP",
        "udp": "UDP",
        "os": "OS",
        "mmu": "MMU",
        "io": "I/O设备",
        "bit": "bit",
        "byte": "字节",
        "int": "int",
        "float": "float",
        "double": "double",
        "exp": "exp",
        "frac": "frac",
        "memcpy": "memcpy",
        "copy_from_kernel": "copy_from_kernel",
        "ksize": "KSIZE",
        "nop": "nop",
    }
    if re.fullmatch(r"[a-z][a-z0-9_+\-/.()#]*", value, flags=re.I):
        value = canonical.get(value.lower(), value)
    curated = _is_curated_concept(value)
    if len(value) > 18 and re.search(r"[\u4e00-\u9fa5]", value):
        return ""
    if (
        not curated
        and re.search(r"[\u4e00-\u9fa5]", value)
        and len(value) > 8
        and re.search(r"通过|用于|表示|负责|提供|解决|确认|同步|需要|完成|关注|区分|参与|限制|组成|使用|为每个|由.+组成", value)
    ):
        return ""
    if len(value) <= 1 and value != "位":
        return ""
    if value in GENERIC_CONCEPT_WORDS or value.lower() in GENERIC_CONCEPT_WORDS:
        return ""
    return value


def _unique_concepts(candidates, limit=8):
    concepts = []
    seen = set()
    for candidate in candidates:
        tag = _normalize_concept_term(candidate)
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        curated = _is_curated_concept(tag)
        if not curated and any(tag in existing and len(existing) > len(tag) for existing in concepts):
            continue
        for index in range(len(concepts) - 1, -1, -1):
            existing = concepts[index]
            existing_curated = _is_curated_concept(existing)
            if curated and tag in existing and len(existing) > len(tag) and not existing_curated:
                seen.discard(existing.lower())
                concepts.pop(index)
                continue
            if not existing_curated and existing in tag and len(tag) > len(existing) and curated:
                seen.discard(existing.lower())
                concepts.pop(index)
        seen.add(key)
        concepts.append(tag)
        if len(concepts) >= limit:
            break
    return concepts


def extract_query_keywords(question, limit=12):
    keywords = []
    for term in tokenize(question):
        if term in STOP_WORDS:
            continue
        if re.fullmatch(r"[0-9]+", term):
            continue
        keywords.append(term)
    return keywords[:limit]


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
    return [block["text"] for block in merged if block.get("text")]


HEADING_PATTERNS = [
    re.compile(r"^(#{1,6})\s+(.+)$"),
    re.compile(r"^(\d+(?:\.\d+){0,3})\s+(.+)$"),
    re.compile(r"^(第[一二三四五六七八九十百千万0-9]+[章节篇讲节])\s+(.+)$"),
]


def _heading_match(line):
    stripped = str(line or "").strip()
    for pattern in HEADING_PATTERNS:
        match = pattern.match(stripped)
        if match:
            if len(match.groups()) == 2:
                return {"marker": match.group(1), "title": match.group(2).strip()}
    return None


def extract_document_sections(text, fallback_title="资料导读"):
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    sections = []
    current_title = fallback_title
    current_lines = []

    def flush():
        content = normalize_text("\n".join(current_lines))
        if content:
            sections.append({"title": current_title, "text": content})

    for raw_line in lines:
        line = raw_line.rstrip()
        heading = _heading_match(line)
        if heading:
            flush()
            current_title = heading["title"] or fallback_title
            current_lines = []
            continue
        if line.strip():
            current_lines.append(line)

    flush()
    if not sections:
        sections.append({"title": fallback_title, "text": normalize_text(text)})
    return sections


def infer_chunk_concepts(text, chapter_title="", limit=6):
    source = " ".join([str(chapter_title or ""), str(text or "")])
    candidates = []
    for label, pattern in CORE_CONCEPT_PATTERNS:
        if pattern.search(source):
            candidates.append(label)
    candidates.extend(
        term
        for term in re.findall(r"\b[A-Za-z_][A-Za-z0-9_+\-/.#]{1,32}\b", source)
        if not re.fullmatch(r"http|https|www|true|false|null|undefined|markdown|course|page|chunk", term, flags=re.I)
    )
    cue_patterns = [
        re.compile(r"(?:核心概念|关键词|标签|考点|概念|机制|算法|结构|模型|函数|接口|类型|策略|流程|问题|方法|结论)[:：是为叫]?\s*([A-Za-z0-9_+\-/.#\u4e00-\u9fa5]{2,18})"),
        re.compile(r"([A-Za-z0-9_+\-/.#\u4e00-\u9fa5]{2,18})(?:是|用于|表示|负责|提供|解决|确认|同步|抽象|映射|转换|溢出|解析|检索|索引|切分)"),
    ]
    for pattern in cue_patterns:
        for match in pattern.finditer(source):
            candidates.extend(re.split(r"[、,，/]|和|与|及|或|vs|VS", match.group(1) or ""))
    candidates.extend(re.findall(r"[\u4e00-\u9fa5A-Za-z0-9_+\-/.#]*(?:系统|内存|进程|线程|缓存|索引|检索|图谱|解析|分块|切块|算法|模型|函数|接口|补码|反码|原码|端序|溢出|精度|握手|控制|调用|内核|用户态|机器码|字节|符号位|浮点数)[\u4e00-\u9fa5A-Za-z0-9_+\-/.#]*", source))
    candidates.extend(term for term in re.findall(r"[\u4e00-\u9fa5]{2,8}", source) if term not in GENERIC_CONCEPT_WORDS)
    concepts = _unique_concepts(candidates, limit=max(limit * 3, limit))
    priority = {label: index for index, (label, _pattern) in enumerate(CORE_CONCEPT_PATTERNS)}
    concepts.sort(key=lambda item: (
        priority.get(item, 999) / 100 + (40 if item in WEAK_CORE_CONCEPTS else 0),
        -source.lower().count(item.lower()),
        -len(item),
    ))
    return concepts[:limit]


def build_knowledge_base(documents=None, chunk_size=None, overlap=None):
    manual_chunking = chunk_size is not None or overlap is not None
    options = normalize_chunk_options(chunk_size=chunk_size, overlap=overlap) if manual_chunking else None
    docs = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {
            "id": f"doc-{index + 1}",
            "name": doc.get("name") or f"资料 {index + 1}",
            "text": normalize_text(doc.get("text", "")),
            "sections": extract_document_sections(doc.get("text", ""), fallback_title=doc.get("name") or f"资料 {index + 1}"),
        }
        for index, doc in enumerate(docs)
        if normalize_text(doc.get("text", ""))
    ]
    chunks = []
    for doc in normalized_docs:
        chunk_index = 0
        for section in doc.get("sections", []):
            for text in chunk_text(
                section["text"],
                chunk_size=options["chunk_size"] if options else None,
                overlap=options["overlap"] if options else None,
            ):
                chunk_index += 1
                tokens = tokenize(text)
                concepts = infer_chunk_concepts(text, chapter_title=section["title"])
                chunks.append({
                    "id": f"{doc['id']}-chunk-{chunk_index}",
                    "documentId": doc["id"],
                    "source": doc["name"],
                    "chunkIndex": chunk_index,
                    "page": (chunk_index - 1) // 3 + 1,
                    "chapterTitle": section["title"],
                    "title": section["title"] or doc["name"],
                    "concepts": concepts,
                    "text": text,
                    "purpose": "从上传资料中自动切出的语义检索片段。",
                    "difficulty": "core",
                    "prerequisites": [],
                    "tokens": tokens,
                    "termFrequency": Counter(tokens),
                })
    return {
        "documents": [
            {
                "id": doc["id"],
                "name": doc["name"],
                "characters": len(doc["text"]),
                "sections": [{"title": section["title"]} for section in doc.get("sections", [])],
            }
            for doc in normalized_docs
        ],
        "chunks": chunks,
        "chunkOptions": (
            {"chunkSize": options["chunk_size"], "overlap": options["overlap"]}
            if options
            else {"mode": AUTO_CHUNK_PROFILE["mode"], "semantic": True}
        ),
        "stats": {
            "documents": len(normalized_docs),
            "chunks": len(chunks),
            "characters": sum(len(doc["text"]) for doc in normalized_docs),
            "totalTerms": sum(len(chunk["tokens"]) for chunk in chunks),
        },
    }


def build_semantic_knowledge_base(documents=None, semantic_chunks=None, chunk_options=None):
    docs = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {
            "id": f"doc-{index + 1}",
            "name": doc.get("name") or f"资料 {index + 1}",
            "text": normalize_text(doc.get("text", "")),
            "sections": extract_document_sections(doc.get("text", ""), fallback_title=doc.get("name") or f"资料 {index + 1}"),
        }
        for index, doc in enumerate(docs)
        if normalize_text(doc.get("text", ""))
    ]
    doc_by_name = {doc["name"]: doc for doc in normalized_docs}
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
        chapter_title = (
            source_spans[0].get("section")
            if source_spans and isinstance(source_spans[0], dict) and source_spans[0].get("section")
            else ((doc_by_name.get(source_name) or normalized_docs[0]).get("sections", [{"title": source_name}])[0]["title"] if normalized_docs else source_name)
        )
        tokens = tokenize(" ".join([title, text, *[str(item) for item in concepts]]))
        chunks.append({
            "id": chunk.get("id") or f"ai-chunk-{index}",
            "documentId": chunk.get("documentId") or (normalized_docs[0]["id"] if normalized_docs else "doc-1"),
            "source": source_name,
            "chunkIndex": index,
            "page": chunk.get("page") or (index - 1) // 3 + 1,
            "chapterTitle": chapter_title,
            "title": title,
            "concepts": concepts,
            "text": text,
            "purpose": chunk.get("purpose") or "",
            "prerequisites": chunk.get("prerequisites") or [],
            "difficulty": chunk.get("difficulty") or "core",
            "sourceSpans": source_spans,
            "tokens": tokens,
            "termFrequency": Counter(tokens),
        })
    if not chunks:
        return build_knowledge_base(documents, **(chunk_options or {}))
    return {
        "documents": [
            {
                "id": doc["id"],
                "name": doc["name"],
                "characters": len(doc["text"]),
                "sections": [{"title": section["title"]} for section in doc.get("sections", [])],
            }
            for doc in normalized_docs
        ],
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
        "stats": {
            "documents": len(normalized_docs),
            "chunks": len(chunks),
            "characters": sum(len(doc["text"]) for doc in normalized_docs),
            "totalTerms": sum(len(chunk["tokens"]) for chunk in chunks),
        },
    }


def retrieve_chunks(kb, question, top_k=4):
    query_terms = extract_query_keywords(question)
    scored = []
    for chunk in kb["chunks"]:
        search_terms = Counter(chunk["termFrequency"])
        for title_term in tokenize(chunk.get("title", "")):
            search_terms[title_term] += 2
        for concept_term in chunk.get("concepts", []) or []:
            for token in tokenize(concept_term):
                search_terms[token] += 2
        for chapter_term in tokenize(chunk.get("chapterTitle", "")):
            search_terms[chapter_term] += 1
        matched = [term for term in query_terms if search_terms.get(term, 0) > 0]
        score = 0
        for term in matched:
            score += 1 + math.log(1 + search_terms[term])
        phrase_bonus = 0
        chunk_text = " ".join(
            [
                chunk.get("chapterTitle", ""),
                chunk.get("title", ""),
                " ".join(chunk.get("concepts", []) or []),
                chunk.get("text", ""),
            ]
        ).lower()
        for term in matched:
            if term in chunk_text:
                phrase_bonus += 0.2
        coverage = len(matched) / max(1, len(query_terms))
        final_score = round(coverage * 1.2 + score / max(1, len(search_terms) or 1) * 3 + phrase_bonus, 4)
        if final_score > 0:
            item = dict(chunk)
            item.pop("termFrequency", None)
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


GRAPH_TEMPLATES = {
    "chapter_learning_route": {
        "label": "章节化知识图谱",
        "node_types": ["chapter", "concept", "exam_point", "formula_or_algorithm", "external_prerequisite"],
        "relation_types": ["prerequisite_of", "belongs_to", "related_to", "easy_to_confuse_with"],
        "default_relation": "related_to",
        "depth_profile": ["chapter", "concept", "formula_or_algorithm", "exam_point", "external_prerequisite"],
        "path_skeleton": "章节 -> 核心概念 -> 公式/算法 -> 高频考点 -> 易混淆分支",
        "entity_types": ["章节标题", "核心概念", "高频考法", "公式与算法"],
    },
    "algorithm_problem_solution": {
        "label": "算法与数据结构图谱",
        "node_types": ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
        "relation_types": ["solves", "optimized_by", "alternative", "implements", "depends_on", "applies_to", "contrasts_with"],
        "default_relation": "solves",
        "depth_profile": ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
        "path_skeleton": "场景 -> 思维模型 -> 方案/算法 -> 实现/变体 -> 复杂度/适用边界",
        "entity_types": ["算法名称", "问题场景", "思维模型", "复杂度结论"],
    },
    "systems_layered": {
        "label": "底层系统与架构图谱",
        "node_types": ["hardware", "kernel", "runtime", "application", "language_abstraction", "mechanism"],
        "relation_types": ["abstracts", "implements", "triggers", "depends_on", "maps_to", "manages"],
        "default_relation": "maps_to",
        "depth_profile": ["hardware", "kernel", "runtime", "application"],
        "path_skeleton": "硬件 -> 内核/运行时 -> 应用/语言抽象",
        "entity_types": ["硬件组件", "系统机制", "语言抽象", "异常触发"],
    },
    "fullstack_component_dependency": {
        "label": "全栈工程依赖图谱",
        "node_types": ["entry_component", "data_access", "service_api", "storage", "styling", "runtime", "auth"],
        "relation_types": ["depends_on", "fetches_data_with", "calls", "styled_by", "renders", "persists_to", "authenticates_with"],
        "default_relation": "depends_on",
        "depth_profile": ["entry_component", "data_access", "service_api", "storage", "styling", "runtime"],
        "path_skeleton": "入口组件 -> 数据访问 -> 服务/API -> 存储/样式/运行环境",
        "entity_types": ["框架组件", "数据库访问", "API 接口", "样式系统"],
    },
}

GRAPH_MODE_ALIASES = {**{mode: mode for mode in GRAPH_TEMPLATES}, "auto": "auto"}


def slugify_graph_name(name):
    return "node-" + re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "-", str(name or "").lower()).strip("-")


def graph_text_blob(kb):
    document_names = " ".join(doc.get("name", "") for doc in kb.get("documents", []))
    chunk_text = " ".join(chunk.get("text", "") for chunk in kb.get("chunks", []))
    return f"{document_names}\n{chunk_text}".lower()


def graph_template(mode):
    return GRAPH_TEMPLATES.get(mode, GRAPH_TEMPLATES["chapter_learning_route"])


def _mode_score(patterns, text):
    return sum(1 for pattern in patterns if re.search(pattern, text, flags=re.IGNORECASE))


def detect_graph_mode(kb, requested_mode="auto"):
    requested = GRAPH_MODE_ALIASES.get(str(requested_mode or "auto"), "auto")
    if requested != "auto":
        return {
            "mode": requested,
            "label": graph_template(requested)["label"],
            "strategy": "manual_override",
            "scores": {},
            "reason": f"Forced to {requested}.",
        }

    text = graph_text_blob(kb)
    scores = {
        "chapter_learning_route": _chapter_score(kb),
        "algorithm_problem_solution": _mode_score(
            [r"\brmq\b", r"st表", r"稀疏表", r"前缀和", r"静态区间", r"线段树", r"树状数组", r"算法", r"复杂度"],
            text,
        ),
        "systems_layered": _mode_score(
            [r"csapp", r"指针", r"虚拟内存", r"\bmmu\b", r"页表", r"缺页", r"内核", r"操作系统", r"地址翻译"],
            text,
        ),
        "fullstack_component_dependency": _mode_score(
            [r"next\.js", r"server component", r"prisma", r"tailwind", r"route handler", r"api", r"react", r"database", r"supabase"],
            text,
        ),
    }
    mode = max(scores, key=lambda item: (scores[item], item))
    if scores[mode] == 0:
        mode = "chapter_learning_route"
    return {
        "mode": mode,
        "label": graph_template(mode)["label"],
        "strategy": "auto_detected",
        "scores": scores,
        "reason": f"Detected from material keywords with top score {scores.get(mode, 0)}.",
    }


def chunk_ids_for_aliases(kb, aliases, limit=4):
    lowered_aliases = [str(alias).lower() for alias in aliases if alias]
    ids = []
    for chunk in kb.get("chunks", []):
        search_blob = "\n".join(
            [
                str(chunk.get("chapterTitle", "")),
                str(chunk.get("title", "")),
                str(chunk.get("text", "")),
            ]
        ).lower()
        if any(alias in search_blob for alias in lowered_aliases):
            ids.append(chunk.get("id"))
        if len(ids) >= limit:
            break
    return [item for item in ids if item]


def make_graph_node(kb, name, node_type, aliases=None, summary="", importance=1.0, metadata=None):
    aliases = aliases or [name]
    source_ids = chunk_ids_for_aliases(kb, aliases)
    hit_count = max(1, len(source_ids))
    return {
        "id": slugify_graph_name(name),
        "name": name,
        "type": node_type,
        "category": node_type,
        "summary": summary or f"{name} is a key node in the current graph mode.",
        "keywords": list(dict.fromkeys([name, *aliases])),
        "sourceChunkIds": source_ids,
        "importance": float(importance),
        "value": hit_count,
        "symbolSize": min(72, 34 + hit_count * 8),
        "mastery": 0.82,
        "weak": False,
        "metadata": metadata or {},
    }


def make_graph_link(source, target, relation_type, label, reason="", weight=1.0, metadata=None):
    return {
        "id": f"edge-{slugify_graph_name(source)}-{slugify_graph_name(target)}-{relation_type}",
        "source": slugify_graph_name(source),
        "target": slugify_graph_name(target),
        "type": relation_type,
        "label": label,
        "value": label,
        "weight": float(weight),
        "reason": reason,
        "metadata": metadata or {},
    }


def unique_graph_nodes(nodes):
    deduped = []
    seen = set()
    for node in nodes:
        if node["id"] in seen:
            continue
        seen.add(node["id"])
        deduped.append(node)
    return deduped


def unique_graph_links(links):
    deduped = []
    seen = set()
    for link in links:
        key = (link["source"], link["target"], link["type"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(link)
    return deduped


def _default_context_metadata(kb, context_coverage=None, context_batches=None, context_strategy=None):
    total_chunks = len(kb.get("chunks", []))
    safe_batches = context_batches if isinstance(context_batches, int) and context_batches > 0 else max(1, math.ceil(total_chunks / 6) if total_chunks else 1)
    coverage = context_coverage or {}
    chunks_read = int(coverage.get("chunksRead", total_chunks) or total_chunks)
    total = int(coverage.get("totalChunks", total_chunks) or total_chunks)
    ratio = coverage.get("coverageRatio")
    if ratio is None:
        ratio = round(chunks_read / total, 3) if total else 1.0
    return {
        "contextCoverage": {
            "chunksRead": chunks_read,
            "totalChunks": total,
            "coverageRatio": float(ratio),
        },
        "contextBatches": safe_batches,
        "contextStrategy": context_strategy or "full_batch_route_summarization",
    }


def _route_step(node_id, title, stage, why_learn_now, learn_after=None, extends_to=None, branch_options=None, recommended_questions=None):
    return {
        "id": f"route-step-{stage}-{slugify_graph_name(node_id or title)}",
        "title": title,
        "nodeId": node_id,
        "stage": stage,
        "whyLearnNow": why_learn_now,
        "learnAfter": learn_after or [],
        "extendsTo": extends_to or [],
        "branchOptions": branch_options or [],
        "recommendedQuestions": recommended_questions or [],
    }


def _node_branch_option(node, fit_for, tradeoff, leads_to=None):
    complexity = (node.get("metadata") or {}).get("complexity") or {}
    return {
        "nodeId": node.get("id"),
        "title": node.get("name"),
        "fitFor": fit_for,
        "tradeoff": tradeoff,
        "complexity": complexity,
        "leadsTo": leads_to or [],
    }


def _graph_node_map(graph):
    return {node.get("id"): node for node in graph.get("nodes", []) if node.get("id")}


def _find_node(graph, preferred_names=None, preferred_types=None):
    preferred_names = preferred_names or []
    preferred_types = preferred_types or []
    nodes = graph.get("nodes", [])
    for name in preferred_names:
        for node in nodes:
            if node.get("name") == name:
                return node
    for node_type in preferred_types:
        for node in nodes:
            if node.get("type") == node_type:
                return node
    return nodes[0] if nodes else None


KNOWN_FORMULA_OR_ALGORITHM_PATTERNS = [
    re.compile(r"O\([^)]+\)"),
    re.compile(r"\$[^$]+\$"),
    re.compile(r"\b(?:st表|稀疏表|线段树|前缀和|二维前缀和|差分|mmu|页表|位扩展|补码|原码|大端|小端)\b", flags=re.IGNORECASE),
]

CONFUSION_HINTS = [
    ("大端", "小端"),
    ("补码", "原码"),
    ("二维前缀和", "线段树"),
    ("流量控制", "拥塞控制"),
]

EXTERNAL_PREREQUISITE_HINTS = {
    "二维前缀和": "一维前缀和",
    "ST表": "倍增思想",
    "线段树": "递归与二叉树",
    "补码": "二进制与有符号数",
    "大端": "字节与内存布局",
    "小端": "字节与内存布局",
    "虚拟内存": "地址空间",
    "MMU": "地址翻译",
}


def _chapter_score(kb):
    score = 0
    for doc in kb.get("documents", []):
        score += len(doc.get("sections", []))
    text = graph_text_blob(kb)
    score += _mode_score([r"高频考法", r"不要混淆", r"公式", r"常考"], text)
    return score


def _candidate_concepts_from_chunk(chunk):
    concepts = [str(item).strip() for item in (chunk.get("concepts") or []) if str(item).strip()]
    if concepts:
        return concepts[:6]
    title_terms = [term for term in unique_terms(tokenize(chunk.get("title", ""))) if len(term) >= 2]
    text_terms = [term for term in unique_terms(tokenize(chunk.get("text", ""))) if 2 <= len(term) <= 10]
    return (title_terms + text_terms)[:5]


def unique_terms(terms):
    result = []
    seen = set()
    for term in terms:
        if term in seen:
            continue
        seen.add(term)
        result.append(term)
    return result


def _formula_algorithm_terms(chunk):
    source = f"{chunk.get('title', '')}\n{chunk.get('text', '')}"
    matches = []
    for pattern in KNOWN_FORMULA_OR_ALGORITHM_PATTERNS:
        for match in pattern.findall(source):
            cleaned = str(match).strip("$ ").strip()
            if cleaned:
                matches.append(cleaned)
    concept_hits = [item for item in _candidate_concepts_from_chunk(chunk) if re.search(r"公式|算法|表|树|和|扩展|补码|原码|端|mmu", item, flags=re.IGNORECASE)]
    return unique_terms(matches + concept_hits)[:4]


def _exam_points_from_chunk(chunk):
    lines = re.split(r"(?<=[。！？!?；;\n])", chunk.get("text", ""))
    items = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if re.search(r"高频考法|常考|不要混淆|易错|注意|区别|对比|适用场景", stripped):
            items.append(re.sub(r"^(高频考法[:：]?)", "", stripped).strip("。；; "))
    return unique_terms(items)[:3]


def _confusion_pairs(chunk):
    text = chunk.get("text", "")
    pairs = []
    for left, right in CONFUSION_HINTS:
        if left in text and right in text and re.search(rf"(混淆|区别|对比|vs|而不是|不同)", text):
            pairs.append((left, right))
    matches = re.findall(r"区分([^和与、，。]+)[和与]([^，。；;]+)", text)
    for left, right in matches:
        pairs.append((left.strip(), right.strip()))
    return pairs[:3]


def _explicit_prerequisite_pairs(chunk):
    text = chunk.get("text", "")
    pairs = []
    if re.search(r"先理解|先掌握|先学|前置", text):
        for concept, prerequisite in EXTERNAL_PREREQUISITE_HINTS.items():
            if concept in text and prerequisite in text:
                pairs.append((prerequisite, concept))
            elif concept in text:
                pairs.append((prerequisite, concept))
    return pairs[:3]


def _maybe_external_prereq(name):
    for token, prerequisite in EXTERNAL_PREREQUISITE_HINTS.items():
        if token.lower() in str(name).lower():
            return prerequisite
    return None


def _chapter_learning_route(graph):
    chapters = [node for node in graph.get("nodes", []) if node.get("type") == "chapter"]
    concepts = [node for node in graph.get("nodes", []) if node.get("type") == "concept"]
    formulas = [node for node in graph.get("nodes", []) if node.get("type") == "formula_or_algorithm"]
    exam_points = [node for node in graph.get("nodes", []) if node.get("type") == "exam_point"]
    external = [node for node in graph.get("nodes", []) if node.get("type") == "external_prerequisite"]
    chapter_map = {node["id"]: node for node in chapters}

    steps = []
    stage = 1
    for chapter in chapters:
        chapter_concepts = [node for node in concepts if chapter["id"] in {link.get("target") for link in graph.get("links", []) if link.get("source") == node["id"] and link.get("type") == "belongs_to"}]
        chapter_formulas = [node for node in formulas if chapter["id"] in {link.get("target") for link in graph.get("links", []) if link.get("source") == node["id"] and link.get("type") == "belongs_to"}]
        chapter_exam_points = [node for node in exam_points if chapter["id"] in {link.get("target") for link in graph.get("links", []) if link.get("source") == node["id"] and link.get("type") == "belongs_to"}]
        anchor = chapter_concepts[0] if chapter_concepts else chapter
        branch_options = [
            _node_branch_option(node, "这是当前章节里容易混淆的高频对比点。", "建议在主线学完后再单独比较。")
            for node in chapter_exam_points[:2]
        ]
        steps.append(
            _route_step(
                anchor.get("id"),
                anchor.get("name"),
                stage,
                f"先从《{chapter.get('name')}》的起点概念入手，后续公式、算法和考点都会围绕它展开。",
                learn_after=[steps[-1]["title"]] if steps else [],
                extends_to=[node.get("name") for node in (chapter_formulas[:2] + chapter_exam_points[:1])],
                branch_options=branch_options,
                recommended_questions=[f"{anchor.get('name')} 为什么是这一章的起点？"],
            )
        )
        stage += 1
        for node in chapter_formulas[:2]:
            steps.append(
                _route_step(
                    node.get("id"),
                    node.get("name"),
                    stage,
                    "把章节里的公式或算法节点接进主线，便于后续做题和推导。",
                    learn_after=[anchor.get("name")],
                    extends_to=[item.get("name") for item in chapter_exam_points[:1]],
                    recommended_questions=[f"{node.get('name')} 解决了这一章的什么问题？"],
                )
            )
            stage += 1
        for node in chapter_exam_points[:1]:
            steps.append(
                _route_step(
                    node.get("id"),
                    node.get("name"),
                    stage,
                    "最后用高频考法收束这一章，帮助你把知识点转成可作答的考点。",
                    learn_after=[chapter_formulas[0].get("name")] if chapter_formulas else [anchor.get("name")],
                    recommended_questions=[f"{node.get('name')} 最容易和什么混淆？"],
                )
            )
            stage += 1
    if external:
        steps.insert(
            0,
            _route_step(
                external[0].get("id"),
                external[0].get("name"),
                1,
                "这是系统补出的资料外前置知识，先补它可以减少当前章节的理解断层。",
                extends_to=[steps[0]["title"]] if steps else [],
                recommended_questions=[f"{external[0].get('name')} 和本章主线怎么接上？"],
            ),
        )
        for index, step in enumerate(steps, 1):
            step["stage"] = index
    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if exam_points and chapters:
        branch_groups.append(
            {
                "id": f"branch-{chapters[0]['id']}",
                "anchorNodeId": steps[0]["nodeId"] if steps else chapters[0]["id"],
                "anchorTitle": steps[0]["title"] if steps else chapters[0]["name"],
                "title": "高频考点与易混淆分支",
                "options": [
                    _node_branch_option(node, "这是当前章节的高频考法或混淆点。", "适合在主线后单独对比记忆。")
                    for node in exam_points[:3]
                ],
            }
        )
    summary = "按照章节起点 -> 核心概念 -> 公式/算法 -> 高频考点的顺序展开，并在需要时补上资料外前置知识。"
    return steps, start_nodes, branch_groups, summary


def _learning_route_for_algorithm(graph):
    node_map = _graph_node_map(graph)
    scenario = _find_node(graph, preferred_types=["scenario"])
    thinking = _find_node(graph, preferred_names=["静态预处理 + 常数时间查询"], preferred_types=["thinking_model"])
    solutions = [node for node in graph.get("nodes", []) if node.get("type") == "solution"]
    implementations = [node for node in graph.get("nodes", []) if node.get("type") == "implementation"]
    complexity = _find_node(graph, preferred_names=["复杂度与适用边界"], preferred_types=["complexity_boundary"])
    preferred_solution_names = ["ST表", "二维前缀和", "线段树"]
    ordered_solutions = []
    for name in preferred_solution_names:
        for node in solutions:
            if node.get("name") == name and node not in ordered_solutions:
                ordered_solutions.append(node)
    ordered_solutions.extend(node for node in solutions if node not in ordered_solutions)
    primary_solution = ordered_solutions[0] if ordered_solutions else None
    linked_implementation = None
    if primary_solution:
        for link in graph.get("links", []):
            if link.get("source") == primary_solution.get("id") and link.get("type") == "implements":
                linked_implementation = node_map.get(link.get("target"))
                if linked_implementation:
                    break
    if not linked_implementation and implementations:
        linked_implementation = implementations[0]

    branch_options = []
    for node in ordered_solutions:
        if node is primary_solution:
            continue
        if node.get("name") == "二维前缀和":
            fit_for = "静态矩形求和或子矩阵累计查询。"
            tradeoff = "查询 O(1)，但一旦频繁更新，重建代价较高。"
        elif node.get("name") == "线段树":
            fit_for = "区间高频更新或需要动态修改的场景。"
            tradeoff = "查询和更新都是 O(log N)，不如纯静态方案极致。"
        else:
            fit_for = "同类静态区间问题的替代解法。"
            tradeoff = "需要结合题目约束比较预处理成本和查询速度。"
        branch_options.append(
            _node_branch_option(
                node,
                fit_for,
                tradeoff,
                leads_to=[complexity.get("name")] if complexity else [],
            )
        )

    steps = []
    if scenario:
        steps.append(
            _route_step(
                scenario.get("id"),
                scenario.get("name"),
                1,
                "先把题目场景和输入输出目标钉住，后续选型才不会跑偏。",
                extends_to=[thinking.get("name")] if thinking else [],
                recommended_questions=[f"{scenario.get('name')} 到底在问什么？"],
            )
        )
    if thinking:
        steps.append(
            _route_step(
                thinking.get("id"),
                thinking.get("name"),
                len(steps) + 1,
                "这一层是解题思维模型，决定你接下来该从预处理、动态维护还是其他方向切入。",
                learn_after=[scenario.get("name")] if scenario else [],
                extends_to=[primary_solution.get("name")] if primary_solution else [],
                branch_options=branch_options,
                recommended_questions=["什么时候值得用预处理换查询速度？"],
            )
        )
    if primary_solution:
        steps.append(
            _route_step(
                primary_solution.get("id"),
                primary_solution.get("name"),
                len(steps) + 1,
                "先吃透一条主方案，再回头比较替代方案，学习成本最低。",
                learn_after=[thinking.get("name")] if thinking else [],
                extends_to=[linked_implementation.get("name")] if linked_implementation else ([complexity.get("name")] if complexity else []),
                recommended_questions=[f"{primary_solution.get('name')} 的查询复杂度和适用边界是什么？"],
            )
        )
    if linked_implementation:
        steps.append(
            _route_step(
                linked_implementation.get("id"),
                linked_implementation.get("name"),
                len(steps) + 1,
                "实现层会把抽象算法变成你真正能写出来和调试的代码结构。",
                learn_after=[primary_solution.get("name")] if primary_solution else [],
                extends_to=[complexity.get("name")] if complexity else [],
                recommended_questions=[f"{linked_implementation.get('name')} 需要哪些预处理细节？"],
            )
        )
    if complexity:
        steps.append(
            _route_step(
                complexity.get("id"),
                complexity.get("name"),
                len(steps) + 1,
                "最后统一比较复杂度、更新代价和适用条件，才能在题目变体里做稳定选型。",
                learn_after=[linked_implementation.get("name")] if linked_implementation else ([primary_solution.get("name")] if primary_solution else []),
                recommended_questions=["哪些情况应该从 ST 表切换到线段树？"],
            )
        )

    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and thinking:
        branch_groups.append(
            {
                "id": f"branch-{thinking.get('id')}",
                "anchorNodeId": thinking.get("id"),
                "anchorTitle": thinking.get("name"),
                "title": "同题多方案分支",
                "options": branch_options,
            }
        )
    progression_summary = "从题目场景入手，先建立预处理思维模型，再学习主方案并比较替代方案的复杂度与更新代价。"
    return steps, start_nodes, branch_groups, progression_summary


def _learning_route_for_systems(graph):
    hardware = _find_node(graph, preferred_names=["MMU"], preferred_types=["hardware"])
    kernel = _find_node(graph, preferred_names=["虚拟内存"], preferred_types=["kernel"])
    pointer = _find_node(graph, preferred_names=["C语言指针"], preferred_types=["language_abstraction", "application"])
    mechanism = _find_node(graph, preferred_names=["缺页异常"], preferred_types=["mechanism"])

    branch_options = []
    if mechanism:
        branch_options.append(
            _node_branch_option(
                mechanism,
                "理解地址访问在失配时是怎样被系统接住的。",
                "它解释的是触发链路，不是主抽象层级本身。",
            )
        )

    steps = []
    if hardware:
        steps.append(
            _route_step(
                hardware.get("id"),
                hardware.get("name"),
                1,
                "先从最底层的地址翻译硬件开始，后面的虚拟化机制才有落点。",
                extends_to=[kernel.get("name")] if kernel else [],
                recommended_questions=["MMU 到底替操作系统做了哪部分地址转换？"],
            )
        )
    if kernel:
        steps.append(
            _route_step(
                kernel.get("id"),
                kernel.get("name"),
                len(steps) + 1,
                "虚拟内存是把硬件细节抽象给进程使用的关键中层。",
                learn_after=[hardware.get("name")] if hardware else [],
                extends_to=[pointer.get("name")] if pointer else [],
                branch_options=branch_options,
                recommended_questions=["缺页异常和虚拟内存管理是怎么串起来的？"],
            )
        )
    if pointer:
        steps.append(
            _route_step(
                pointer.get("id"),
                pointer.get("name"),
                len(steps) + 1,
                "最后回到语言层，你会知道指针为什么不是悬浮概念，而是虚拟地址抽象的上层接口。",
                learn_after=[kernel.get("name")] if kernel else [],
                recommended_questions=["指针操作为什么会牵动虚拟地址空间？"],
            )
        )
    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and kernel:
        branch_groups.append(
            {
                "id": f"branch-{kernel.get('id')}",
                "anchorNodeId": kernel.get("id"),
                "anchorTitle": kernel.get("name"),
                "title": "机制延伸",
                "options": branch_options,
            }
        )
    progression_summary = "先看 MMU 这样的硬件地址翻译，再理解虚拟内存如何管理抽象，最后映射到 C 语言指针等上层概念。"
    return steps, start_nodes, branch_groups, progression_summary


def _learning_route_for_fullstack(graph):
    entry = _find_node(graph, preferred_names=["Server Component"], preferred_types=["entry_component"])
    data_access = _find_node(graph, preferred_names=["Prisma"], preferred_types=["data_access"])
    service_api = _find_node(graph, preferred_names=["Route Handler API"], preferred_types=["service_api"])
    styling = _find_node(graph, preferred_names=["Tailwind CSS"], preferred_types=["styling"])

    branch_options = []
    if service_api:
        branch_options.append(
            _node_branch_option(
                service_api,
                "需要封装服务边界、统一输入输出或复用后端逻辑时。",
                "多一层接口抽象，链路更清晰但调试路径更长。",
            )
        )
    if styling:
        branch_options.append(
            _node_branch_option(
                styling,
                "界面交付阶段需要把组件语义和视觉系统绑定起来时。",
                "它不参与数据获取，但会影响组件可复用和维护成本。",
            )
        )

    steps = []
    if entry:
        steps.append(
            _route_step(
                entry.get("id"),
                entry.get("name"),
                1,
                "先锁定页面入口组件，后面的数据流和依赖链才能顺着一个真实触发点展开。",
                extends_to=[data_access.get("name")] if data_access else [],
                branch_options=branch_options,
                recommended_questions=["这个入口组件最先依赖谁来拿数据？"],
            )
        )
    if data_access:
        steps.append(
            _route_step(
                data_access.get("id"),
                data_access.get("name"),
                len(steps) + 1,
                "数据访问层通常是最先影响功能正确性的依赖，先学它最容易建立全链路心智模型。",
                learn_after=[entry.get("name")] if entry else [],
                extends_to=[service_api.get("name")] if service_api else [],
                recommended_questions=["Prisma 在这条链路里负责什么边界？"],
            )
        )
    if service_api:
        steps.append(
            _route_step(
                service_api.get("id"),
                service_api.get("name"),
                len(steps) + 1,
                "服务接口决定数据如何被封装和暴露，是调试请求问题的关键一层。",
                learn_after=[data_access.get("name")] if data_access else [],
                extends_to=[styling.get("name")] if styling else [],
                recommended_questions=["什么时候应该让组件直接查库，什么时候通过 API？"],
            )
        )
    if styling:
        steps.append(
            _route_step(
                styling.get("id"),
                styling.get("name"),
                len(steps) + 1,
                "最后补上样式和展示层，把功能依赖和用户可见交互串成完整链路。",
                learn_after=[service_api.get("name")] if service_api else ([data_access.get("name")] if data_access else []),
                recommended_questions=["Tailwind 在这个组件体系里承担的是局部样式还是设计系统角色？"],
            )
        )
    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and entry:
        branch_groups.append(
            {
                "id": f"branch-{entry.get('id')}",
                "anchorNodeId": entry.get("id"),
                "anchorTitle": entry.get("name"),
                "title": "入口组件延伸",
                "options": branch_options,
            }
        )
    progression_summary = "从入口组件出发，先摸清数据访问，再沿着服务边界和样式依赖往外扩展，形成完整的工程数据流。"
    return steps, start_nodes, branch_groups, progression_summary


def build_learning_route(graph, kb):
    mode = graph.get("mode") or "chapter_learning_route"
    if mode == "chapter_learning_route":
        return _chapter_learning_route(graph)
    if mode == "systems_layered":
        return _learning_route_for_systems(graph)
    if mode == "fullstack_component_dependency":
        return _learning_route_for_fullstack(graph)
    return _learning_route_for_algorithm(graph)


def _append_unique_node_id(items, node_id):
    if node_id and node_id not in items:
        items.append(node_id)


def build_graph_roadmap(graph):
    nodes = [node for node in graph.get("nodes", []) if node.get("id")]
    node_ids = {node["id"] for node in nodes}
    graph_order = {node["id"]: index for index, node in enumerate(nodes)}
    name_to_id = {node.get("name"): node.get("id") for node in nodes if node.get("name")}
    steps = graph.get("learningRoute") or []
    route_ids = []
    for step in steps:
        node_id = step.get("nodeId")
        if node_id in node_ids and node_id not in route_ids:
            route_ids.append(node_id)
    route_index = {node_id: index for index, node_id in enumerate(route_ids)}

    def sort_key(node_id):
        return (route_index.get(node_id, 1_000_000), graph_order.get(node_id, 1_000_000), str(node_id))

    direct_prerequisites = {node["id"]: [] for node in nodes}
    direct_successors = {node["id"]: [] for node in nodes}
    for link in graph.get("links", []):
        source = link.get("source")
        target = link.get("target")
        relation = link.get("type")
        if source not in node_ids or target not in node_ids:
            continue
        if relation == "prerequisite_of":
            _append_unique_node_id(direct_prerequisites[target], source)
            _append_unique_node_id(direct_successors[source], target)
        elif relation == "depends_on":
            _append_unique_node_id(direct_prerequisites[source], target)
            _append_unique_node_id(direct_successors[target], source)

    for index, node_id in enumerate(route_ids):
        if index > 0:
            _append_unique_node_id(direct_prerequisites[node_id], route_ids[index - 1])
        step = steps[index] if index < len(steps) else {}
        for title in step.get("learnAfter") or []:
            prerequisite_id = name_to_id.get(title) or (title if title in node_ids else None)
            if prerequisite_id and prerequisite_id != node_id:
                _append_unique_node_id(direct_prerequisites[node_id], prerequisite_id)

    route_next = {
        route_ids[index]: route_ids[index + 1]
        for index in range(len(route_ids) - 1)
    }

    def all_prerequisites_for(node_id):
        seen = set()

        def visit(current_id):
            for prerequisite_id in sorted(direct_prerequisites.get(current_id, []), key=sort_key):
                if prerequisite_id == node_id:
                    continue
                if prerequisite_id in seen:
                    continue
                seen.add(prerequisite_id)
                visit(prerequisite_id)

        visit(node_id)
        return sorted(seen, key=sort_key)

    source_node_id = None
    candidates = list(graph.get("startNodes") or [])
    if route_ids:
        candidates.append(route_ids[0])
    for candidate in candidates:
        if candidate in node_ids:
            source_node_id = candidate
            break
    if not source_node_id:
        no_prerequisite_nodes = [
            node["id"]
            for node in nodes
            if not direct_prerequisites.get(node["id"])
        ]
        if no_prerequisite_nodes:
            source_node_id = sorted(no_prerequisite_nodes, key=sort_key)[0]
    if not source_node_id and nodes:
        source_node_id = nodes[0]["id"]

    roadmap_nodes = []
    for node in nodes:
        node_id = node["id"]
        direct_ids = sorted(direct_prerequisites.get(node_id, []), key=sort_key)
        next_id = route_next.get(node_id)
        if not next_id:
            successors = sorted(direct_successors.get(node_id, []), key=sort_key)
            next_id = successors[0] if successors else None
        roadmap_nodes.append(
            {
                "nodeId": node_id,
                "prerequisiteNodeIds": all_prerequisites_for(node_id),
                "directPrerequisiteNodeIds": direct_ids,
                "nextNodeId": next_id,
            }
        )

    return {
        "sourceNodeId": source_node_id or "",
        "nodes": roadmap_nodes,
    }


def augment_graph_for_learning_route(graph, kb, context_coverage=None, context_batches=None, context_strategy=None):
    metadata = _default_context_metadata(kb, context_coverage=context_coverage, context_batches=context_batches, context_strategy=context_strategy)
    steps = graph.get("learningRoute") or []
    start_nodes = graph.get("startNodes") or []
    branch_groups = graph.get("branchGroups") or []
    progression_summary = graph.get("progressionSummary") or ""
    if not steps:
        steps, start_nodes, branch_groups, progression_summary = build_learning_route(graph, kb)
    graph_with_route = {**graph, "learningRoute": steps, "startNodes": start_nodes}
    return {
        **graph,
        "learningRoute": steps,
        "startNodes": start_nodes,
        "branchGroups": branch_groups,
        "progressionSummary": progression_summary,
        "roadmap": build_graph_roadmap(graph_with_route),
        "contextCoverage": graph.get("contextCoverage") or metadata["contextCoverage"],
        "contextBatches": graph.get("contextBatches") or metadata["contextBatches"],
        "contextStrategy": graph.get("contextStrategy") or metadata["contextStrategy"],
    }


def _algorithm_graph(kb):
    text = graph_text_blob(kb)
    nodes = [
        make_graph_node(
            kb,
            "二维 RMQ 问题" if "二维" in text or "rmq" in text else "静态区间查询",
            "scenario",
            aliases=["二维 rmq", "二维 rmq 问题", "静态区间", "区间查询", "rmq"],
            summary="A problem scenario focused on static range query speed.",
            metadata={"scenario": "static_query"},
        ),
        make_graph_node(
            kb,
            "静态预处理 + 常数时间查询",
            "thinking_model",
            aliases=["预处理", "静态查询", "常数时间查询"],
            summary="Precompute enough structure so each query is cheap.",
            metadata={"thinkingModel": "precompute_then_query"},
        ),
    ]
    if re.search(r"st表|稀疏表", text):
        nodes.append(
            make_graph_node(
                kb,
                "ST表",
                "solution",
                aliases=["st表", "稀疏表", "sparse table"],
                summary="Sparse table for static RMQ-style queries.",
                metadata={"complexity": {"query": "O(1)", "update": "O(N log N) rebuild"}, "tradeoffs": ["best for static queries"]},
            )
        )
        nodes.append(
            make_graph_node(
                kb,
                "稀疏表预处理",
                "implementation",
                aliases=["稀疏表预处理", "倍增表", "sparse table preprocess"],
                summary="Build logs and jump table before queries.",
            )
        )
    if re.search(r"前缀和|二维前缀和", text):
        nodes.append(
            make_graph_node(
                kb,
                "二维前缀和",
                "solution",
                aliases=["二维前缀和", "prefix sum", "二维累积和"],
                summary="2D prefix sums answer static submatrix sums in O(1).",
                metadata={"complexity": {"query": "O(1)", "update": "O(NM) rebuild"}, "tradeoffs": ["great for rectangle sums"]},
            )
        )
        nodes.append(
            make_graph_node(
                kb,
                "二维累积和矩阵",
                "implementation",
                aliases=["二维累积和", "积分图"],
                summary="Store cumulative sums for rectangular inclusion-exclusion.",
            )
        )
    if re.search(r"线段树|高频更新|fenwick|树状数组", text):
        nodes.append(
            make_graph_node(
                kb,
                "线段树",
                "solution",
                aliases=["线段树", "segment tree", "高频更新"],
                summary="A dynamic structure when range updates or point updates are frequent.",
                metadata={"complexity": {"query": "O(log N)", "update": "O(log N)"}, "tradeoffs": ["better for updates"]},
            )
        )
    nodes.append(
        make_graph_node(
            kb,
            "复杂度与适用边界",
            "complexity_boundary",
            aliases=["复杂度", "适用场景", "高频更新", "静态查询"],
            summary="Capture query/update tradeoffs between competing solutions.",
        )
    )
    nodes = unique_graph_nodes(nodes)

    links = [
        make_graph_link("二维 RMQ 问题" if "二维" in text or "rmq" in text else "静态区间查询", "静态预处理 + 常数时间查询", "applies_to", "适用"),
    ]
    node_names = {node["name"] for node in nodes}
    if "ST表" in node_names:
        links.extend(
            [
                make_graph_link("静态预处理 + 常数时间查询", "ST表", "solves", "求解"),
                make_graph_link("ST表", "稀疏表预处理", "implements", "实现方式"),
                make_graph_link("ST表", "复杂度与适用边界", "applies_to", "复杂度"),
            ]
        )
    if "二维前缀和" in node_names:
        links.extend(
            [
                make_graph_link("静态预处理 + 常数时间查询", "二维前缀和", "solves", "求解"),
                make_graph_link("二维前缀和", "二维累积和矩阵", "implements", "实现方式"),
                make_graph_link("二维前缀和", "复杂度与适用边界", "applies_to", "复杂度"),
            ]
        )
    if "ST表" in node_names and "二维前缀和" in node_names:
        links.append(make_graph_link("ST表", "二维前缀和", "alternative", "替代方案", metadata={"condition": "static_range_queries"}))
    if "线段树" in node_names:
        links.extend(
            [
                make_graph_link("线段树", "复杂度与适用边界", "optimized_by", "更新友好", metadata={"condition": "high_frequency_updates"}),
                make_graph_link("线段树", "ST表", "contrasts_with", "对比"),
            ]
        )
    return unique_graph_links(links), nodes


def _chapter_graph(kb):
    chapter_nodes = []
    chapter_order = []
    for doc in kb.get("documents", []):
        for section in doc.get("sections", []) or [{"title": doc.get("name", "资料导读")}]:
            title = section.get("title") or doc.get("name", "资料导读")
            if title not in chapter_order:
                chapter_order.append(title)
    if not chapter_order:
        chapter_order = ["资料导读"]

    for title in chapter_order:
        chapter_nodes.append(
            make_graph_node(
                kb,
                title,
                "chapter",
                aliases=[title],
                summary=f"{title} is a chapter node derived from document headings.",
                metadata={"chapter": True},
            )
        )

    concept_nodes = []
    exam_nodes = []
    formula_nodes = []
    external_nodes = []
    links = []
    existing_names = set()

    for chunk in kb.get("chunks", []):
        chapter_title = chunk.get("chapterTitle") or chapter_order[0]
        chapter_id = slugify_graph_name(chapter_title)
        chunk_concepts = _candidate_concepts_from_chunk(chunk)
        for concept in chunk_concepts[:4]:
            if concept in existing_names:
                node_id = slugify_graph_name(concept)
            else:
                concept_nodes.append(
                    make_graph_node(
                        kb,
                        concept,
                        "concept",
                        aliases=[concept],
                        summary=f"{concept} is a core concept extracted from the current chapter.",
                        metadata={"chapterTitle": chapter_title},
                    )
                )
                existing_names.add(concept)
                node_id = slugify_graph_name(concept)
            links.append(make_graph_link(concept, chapter_title, "belongs_to", "属于", reason="Concept appears in this chapter."))

        for formula in _formula_algorithm_terms(chunk):
            if formula not in existing_names:
                formula_nodes.append(
                    make_graph_node(
                        kb,
                        formula,
                        "formula_or_algorithm",
                        aliases=[formula],
                        summary=f"{formula} is a formula or algorithm node extracted from the material.",
                        metadata={"chapterTitle": chapter_title},
                    )
                )
                existing_names.add(formula)
            links.append(make_graph_link(formula, chapter_title, "belongs_to", "属于", reason="Formula or algorithm belongs to this chapter."))
            for concept in chunk_concepts[:2]:
                links.append(make_graph_link(concept, formula, "related_to", "相关", reason="They co-occur in the same chunk."))

        for exam_point in _exam_points_from_chunk(chunk):
            exam_name = f"考点：{exam_point}"
            if exam_name not in existing_names:
                exam_nodes.append(
                    make_graph_node(
                        kb,
                        exam_name,
                        "exam_point",
                        aliases=[exam_point, exam_name],
                        summary=f"{exam_point} is a high-frequency exam point extracted from the chapter.",
                        metadata={"chapterTitle": chapter_title, "examFocus": True},
                    )
                )
                existing_names.add(exam_name)
            links.append(make_graph_link(exam_name, chapter_title, "belongs_to", "属于", reason="Exam point belongs to this chapter."))
            for concept in chunk_concepts[:1]:
                links.append(make_graph_link(concept, exam_name, "related_to", "相关", reason="This concept supports the exam point."))

        for left, right in _confusion_pairs(chunk):
            if left == right:
                continue
            if left not in existing_names:
                concept_nodes.append(
                    make_graph_node(
                        kb,
                        left,
                        "concept",
                        aliases=[left],
                        summary=f"{left} is a concept extracted from a confusion contrast in this chapter.",
                        metadata={"chapterTitle": chapter_title, "confusionAnchor": True},
                    )
                )
                existing_names.add(left)
                links.append(make_graph_link(left, chapter_title, "belongs_to", "属于", reason="Confusion contrast concept belongs to this chapter."))
            if right not in existing_names:
                concept_nodes.append(
                    make_graph_node(
                        kb,
                        right,
                        "concept",
                        aliases=[right],
                        summary=f"{right} is a concept extracted from a confusion contrast in this chapter.",
                        metadata={"chapterTitle": chapter_title, "confusionAnchor": True},
                    )
                )
                existing_names.add(right)
                links.append(make_graph_link(right, chapter_title, "belongs_to", "属于", reason="Confusion contrast concept belongs to this chapter."))
            links.append(make_graph_link(left, right, "easy_to_confuse_with", "易混淆", reason="Material explicitly asks learners to distinguish these points."))

        for concept in chunk_concepts[:2]:
            prerequisite = _maybe_external_prereq(concept)
            if not prerequisite:
                continue
            if prerequisite not in existing_names and len(external_nodes) < 3:
                external_nodes.append(
                    make_graph_node(
                        kb,
                        prerequisite,
                        "external_prerequisite",
                        aliases=[prerequisite],
                        summary=f"{prerequisite} is an external prerequisite injected to bridge a knowledge gap.",
                        metadata={"external": True, "reason": "prerequisite_gap"},
                    )
                )
                existing_names.add(prerequisite)
            links.append(make_graph_link(prerequisite, concept, "prerequisite_of", "前置知识", reason="System inferred a prerequisite gap for this concept."))

        for prerequisite, concept in _explicit_prerequisite_pairs(chunk):
            if concept not in existing_names:
                concept_nodes.append(
                    make_graph_node(
                        kb,
                        concept,
                        "concept",
                        aliases=[concept],
                        summary=f"{concept} is a concept extracted from an explicit prerequisite statement.",
                        metadata={"chapterTitle": chapter_title},
                    )
                )
                existing_names.add(concept)
                links.append(make_graph_link(concept, chapter_title, "belongs_to", "属于", reason="Explicit prerequisite target belongs to this chapter."))
            if prerequisite not in existing_names and len(external_nodes) < 3:
                external_nodes.append(
                    make_graph_node(
                        kb,
                        prerequisite,
                        "external_prerequisite",
                        aliases=[prerequisite],
                        summary=f"{prerequisite} is an explicit prerequisite referenced by the material.",
                        metadata={"external": True, "reason": "explicit_prerequisite"},
                    )
                )
                existing_names.add(prerequisite)
            links.append(make_graph_link(prerequisite, concept, "prerequisite_of", "前置知识", reason="Material explicitly says this concept should be learned first."))

        prerequisite_names = [str(item).strip() for item in (chunk.get("prerequisites") or []) if str(item).strip()]
        for prerequisite in prerequisite_names[:2]:
            if prerequisite not in existing_names:
                external_nodes.append(
                    make_graph_node(
                        kb,
                        prerequisite,
                        "external_prerequisite",
                        aliases=[prerequisite],
                        summary=f"{prerequisite} is a prerequisite referenced by the chunk.",
                        metadata={"external": True, "reason": "chunk_prerequisite"},
                    )
                )
                existing_names.add(prerequisite)
            for concept in chunk_concepts[:2]:
                links.append(make_graph_link(prerequisite, concept, "prerequisite_of", "前置知识", reason="Chunk prerequisite metadata references this concept."))

    nodes = unique_graph_nodes(chapter_nodes + concept_nodes + exam_nodes + formula_nodes + external_nodes)
    node_ids = {node["id"] for node in nodes}
    filtered_links = [
        link for link in unique_graph_links(links)
        if link.get("source") in node_ids and link.get("target") in node_ids and link.get("type") in GRAPH_TEMPLATES["chapter_learning_route"]["relation_types"]
    ]
    return filtered_links, nodes


def _chunk_core_concepts(kb, limit_per_chunk=8, total_limit=24):
    concepts = []
    for chunk in kb.get("chunks", []):
        chunk_concepts = [str(item).strip() for item in (chunk.get("concepts") or []) if str(item).strip()]
        if not chunk_concepts:
            chunk_concepts = infer_chunk_concepts(chunk.get("text", ""), chapter_title=chunk.get("title", ""), limit=limit_per_chunk)
        for concept in chunk_concepts[:limit_per_chunk]:
            if concept and concept not in concepts:
                concepts.append(concept)
            if len(concepts) >= total_limit:
                return concepts
    return concepts


def _system_node_type_for_concept(concept):
    value = str(concept or "").lower()
    if re.search(r"mmu|硬件|缓存|cache|byte|字节", value, flags=re.I):
        return "hardware"
    if re.search(r"虚拟内存|物理内存|内核|用户态|系统调用|缺页|进程|线程|操作系统", value, flags=re.I):
        return "kernel"
    if re.search(r"补码|反码|原码|浮点|float|double|int|符号位|端序|类型转换|机器码|nop", value, flags=re.I):
        return "language_abstraction"
    if re.search(r"memcpy|copy_from_kernel|ksize", value, flags=re.I):
        return "runtime"
    return "mechanism"


def _systems_graph(kb):
    nodes = [
        make_graph_node(kb, "C语言指针", "language_abstraction", aliases=["c 语言指针", "c语言指针", "pointer"]),
        make_graph_node(kb, "虚拟内存", "kernel", aliases=["虚拟内存", "virtual memory"]),
        make_graph_node(kb, "MMU", "hardware", aliases=["mmu", "内存管理单元"]),
        make_graph_node(kb, "缺页异常", "mechanism", aliases=["缺页异常", "page fault"]),
    ]
    links = [
        make_graph_link("C语言指针", "虚拟内存", "maps_to", "地址映射"),
        make_graph_link("MMU", "虚拟内存", "implements", "硬件实现"),
        make_graph_link("虚拟内存", "缺页异常", "triggers", "触发"),
    ]
    existing_names = {node["name"] for node in nodes}
    anchor = "虚拟内存" if "虚拟内存" in existing_names else "MMU"
    for concept in _chunk_core_concepts(kb):
        if concept in existing_names:
            continue
        node_type = _system_node_type_for_concept(concept)
        nodes.append(
            make_graph_node(
                kb,
                concept,
                node_type,
                aliases=[concept],
                summary=f"{concept} is a core tag extracted from the current systems material.",
                metadata={"source": "chunk_concepts"},
            )
        )
        existing_names.add(concept)
        if node_type == "hardware":
            links.append(make_graph_link(concept, anchor, "implements", "支撑"))
        elif node_type in {"language_abstraction", "runtime"}:
            links.append(make_graph_link(concept, anchor, "maps_to", "映射到"))
        else:
            links.append(make_graph_link(concept, anchor, "depends_on", "依赖"))
    nodes = unique_graph_nodes(nodes)
    links = unique_graph_links(links)
    return links, nodes


def _fullstack_graph(kb):
    nodes = [
        make_graph_node(kb, "Server Component", "entry_component", aliases=["server component", "next.js", "nextjs"]),
        make_graph_node(kb, "Prisma", "data_access", aliases=["prisma"]),
        make_graph_node(kb, "Route Handler API", "service_api", aliases=["route handler", "api"]),
        make_graph_node(kb, "Tailwind CSS", "styling", aliases=["tailwind", "tailwind css"]),
    ]
    links = [
        make_graph_link("Server Component", "Prisma", "fetches_data_with", "数据获取"),
        make_graph_link("Server Component", "Tailwind CSS", "styled_by", "样式"),
        make_graph_link("Server Component", "Route Handler API", "calls", "调用"),
    ]
    existing_names = {node["name"] for node in nodes}
    for concept in _chunk_core_concepts(kb, total_limit=16):
        if concept in existing_names:
            continue
        nodes.append(
            make_graph_node(
                kb,
                concept,
                "service_api",
                aliases=[concept],
                summary=f"{concept} is a core tag extracted from the current fullstack material.",
                metadata={"source": "chunk_concepts"},
            )
        )
        links.append(make_graph_link("Server Component", concept, "depends_on", "依赖"))
        existing_names.add(concept)
    nodes = unique_graph_nodes(nodes)
    links = unique_graph_links(links)
    return links, nodes


def extract_graph(kb, graph_mode="auto"):
    detection = detect_graph_mode(kb, graph_mode)
    mode = detection["mode"]
    template = graph_template(mode)
    if mode == "chapter_learning_route":
        links, nodes = _chapter_graph(kb)
    elif mode == "systems_layered":
        links, nodes = _systems_graph(kb)
    elif mode == "fullstack_component_dependency":
        links, nodes = _fullstack_graph(kb)
    else:
        links, nodes = _algorithm_graph(kb)
    graph = {
        "engine": "KnowBook template-driven GraphRAG JSON",
        "mode": mode,
        "modeLabel": template["label"],
        "detection": detection,
        "allowedNodeTypes": template["node_types"],
        "allowedRelationTypes": template["relation_types"],
        "categories": [{"name": name} for name in template["node_types"]],
        "depthProfile": template["depth_profile"],
        "metadata": {
            "pathSkeleton": template["path_skeleton"],
            "chapterSource": "document_headings_first" if mode == "chapter_learning_route" else "mode_template",
            "nodeSourcePolicy": "deterministic_compiler",
            "externalPrerequisitesEnabled": mode == "chapter_learning_route",
            "ragflowGuidance": {
                "entityTypes": template["entity_types"],
                "relationDictionary": template["relation_types"],
            },
        },
        "nodes": nodes,
        "links": links,
    }
    return augment_graph_for_learning_route(graph, kb)


def highlight_path(graph, answer, question):
    evidence = f"{question}\n{answer.get('answer', '')}\n" + "\n".join(chunk["text"] for chunk in answer.get("retrieved", []))
    terms = set(tokenize(evidence))
    node_ids = [node["id"] for node in graph["nodes"] if node["name"] in terms or node["name"] in evidence][:8]
    return {
        "focusNodeId": node_ids[0] if node_ids else (graph["nodes"][0]["id"] if graph["nodes"] else ""),
        "nodeIds": node_ids,
        "linkIds": [link["id"] for link in graph["links"] if link["source"] in node_ids and link["target"] in node_ids],
        "explanation": f"已高亮 {len(node_ids)} 个与当前问答相关的知识节点。",
    }


def generate_exercises(graph, path, count=3):
    focus = path.get("nodeIds") or [node["id"] for node in graph["nodes"]]
    nodes = [node for node in graph["nodes"] if node["id"] in focus][:count]
    return [
        {
            "id": f"target-{index + 1}",
            "nodeId": node["id"],
            "nodeName": node["name"],
            "question": f"请解释“{node['name']}”在当前资料中的作用，并写出一个引用线索。",
            "expectedKeywords": tokenize(node["name"])[:4] or [node["name"]],
        }
        for index, node in enumerate(nodes)
    ]


def grade_exercises(exercises, answers):
    feedback = []
    for exercise in exercises:
        answer_terms = set(tokenize(answers.get(exercise["id"], "")))
        matched = [term for term in exercise["expectedKeywords"] if term in answer_terms]
        mastery = len(matched) / max(1, len(exercise["expectedKeywords"]))
        feedback.append({
            "id": exercise["id"],
            "nodeId": exercise["nodeId"],
            "nodeName": exercise["nodeName"],
            "mastery": round(mastery, 2),
            "correct": mastery >= 0.35,
        })
    return {
        "total": len(exercises),
        "score": len([item for item in feedback if item["correct"]]),
        "weakNodeIds": [item["nodeId"] for item in feedback if item["mastery"] < 0.6],
        "nodeMastery": {item["nodeId"]: item["mastery"] for item in feedback},
        "feedback": feedback,
    }

