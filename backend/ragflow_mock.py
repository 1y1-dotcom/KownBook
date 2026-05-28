import math
import re
from collections import Counter

try:
    import jieba as _jieba
    _HAS_JIEBA = True
except ImportError:
    _HAS_JIEBA = False


DEFAULT_TEXT = """
CoursePilot AI 是一个面向学生的 AI 资料学习系统。用户上传课程资料后，系统会解析文件、切分文本、建立知识库，并基于资料进行问答。
RAG 的核心流程是先检索资料片段，再让大模型基于资料回答。回答应该展示引用来源，避免凭空编造。
TCP 三次握手用于确认客户端和服务端的发送能力、接收能力都正常，并同步初始序列号。如果只有两次握手，服务端无法确认客户端是否收到了自己的确认响应，可能导致连接状态不一致。
RAGFlow 风格流程包含上传课程资料、解析 chunk、抽取知识点和关系、返回答案引用、展示知识图谱。
DeepTutor 风格辅导强调 Chat、Quiz、Visualize、Memory 在同一学习上下文中协作，根据答题结果更新薄弱节点。
"""


STOP_WORDS = {"的", "了", "和", "是", "在", "可以", "应该", "什么", "为什么", "怎么", "如何"}
DEFAULT_CHUNK_OPTIONS = {
    "chunk_size": 900,
    "overlap": 180,
    "min_chunk_size": 180,
    "max_chunk_size": 2000,
    "min_overlap": 0,
    "max_overlap": 400,
    "min_gap": 20,
}


def normalize_text(text):
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n")).strip()


def tokenize(text):
    text = normalize_text(text).lower()
    latin = re.findall(r"[a-z0-9]+", text)
    if _HAS_JIEBA:
        chinese_words = [word.strip() for word in _jieba.cut(text) if re.search(r"[\u4e00-\u9fa5]", word) and len(word.strip()) > 1]
    else:
        chinese_phrases = re.findall(r"[\u4e00-\u9fa5]{2,}", text)
        chinese_words = []
        for phrase in chinese_phrases:
            chinese_words.extend(phrase[index:index + 2] for index in range(max(0, len(phrase) - 1)))
        chinese_words = [*chinese_phrases, *chinese_words]
    return [term for term in [*latin, *chinese_words] if len(term) > 1 and term not in STOP_WORDS]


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
        if not current and len(sentence) > chunk_size:
            step = max(1, chunk_size - (overlap or 0))
            for i in range(0, len(sentence), step):
                chunks.append(sentence[i:i + chunk_size].strip())
            continue
        current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks or [normalize_text(text)]


def build_knowledge_base(documents=None, chunk_size=None, overlap=None):
    options = normalize_chunk_options(chunk_size=chunk_size, overlap=overlap)
    docs = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {"id": f"doc-{index + 1}", "name": doc.get("name") or f"资料 {index + 1}", "text": normalize_text(doc.get("text", ""))}
        for index, doc in enumerate(docs)
        if normalize_text(doc.get("text", ""))
    ]
    chunks = []
    for doc in normalized_docs:
        for index, text in enumerate(chunk_text(doc["text"], chunk_size=options["chunk_size"], overlap=options["overlap"])):
            tokens = tokenize(text)
            chunks.append({
                "id": f"{doc['id']}-chunk-{index + 1}",
                "documentId": doc["id"],
                "source": doc["name"],
                "chunkIndex": index + 1,
                "page": index // 3 + 1,
                "text": text,
                "tokens": tokens,
                "termFrequency": Counter(tokens),
            })
    return {
        "documents": [{"id": doc["id"], "name": doc["name"], "characters": len(doc["text"])} for doc in normalized_docs],
        "chunks": chunks,
        "chunkOptions": {"chunkSize": options["chunk_size"], "overlap": options["overlap"]},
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
        {"id": f"doc-{index + 1}", "name": doc.get("name") or f"资料 {index + 1}", "text": normalize_text(doc.get("text", ""))}
        for index, doc in enumerate(docs)
        if normalize_text(doc.get("text", ""))
    ]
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
            "page": chunk.get("page") or (index - 1) // 3 + 1,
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
        "documents": [{"id": doc["id"], "name": doc["name"], "characters": len(doc["text"])} for doc in normalized_docs],
        "chunks": chunks,
        "chunkOptions": {
            "chunkSize": (chunk_options or {}).get("chunk_size"),
            "overlap": (chunk_options or {}).get("overlap"),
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
    query_terms = tokenize(question)
    total_chunks = len(kb["chunks"])
    df = {}
    for term in set(query_terms):
        df[term] = sum(1 for chunk in kb["chunks"] if chunk["termFrequency"].get(term, 0) > 0)
    scored = []
    for chunk in kb["chunks"]:
        matched = []
        score = 0
        for term in query_terms:
            tf = chunk["termFrequency"].get(term, 0)
            if tf > 0:
                matched.append(term)
                idf = math.log(total_chunks / (1 + df.get(term, 0)))
                score += idf * (1 + math.log(1 + tf))
        coverage = len(matched) / max(1, len(query_terms))
        final_score = round(coverage * 0.75 + score / max(1, len(chunk["tokens"])) * 3, 4)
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
        return {"answer": "资料中没有明确提到。建议先上传或粘贴包含该知识点的资料，再重新提问。", "citations": [], "retrieved": retrieved}
    citations = [
        {
            "source": chunk["source"],
            "page": chunk["page"],
            "chunkIndex": chunk["chunkIndex"],
            "score": chunk["score"],
            "quote": chunk["text"][:200],
        }
        for chunk in retrieved[:3]
    ]
    top = retrieved[0]
    evidence = top["text"][:400]
    key_terms = ", ".join(top.get("matchedTerms", [])[:5] or tokenize(evidence)[:5])
    answer = (
        f"根据上传资料，以下是基于检索片段的分析：\n\n"
        f"> {evidence.strip()}\n\n"
        f"**关键概念**：{key_terms}\n"
        f"**置信度**：{round(top['score'] * 100)}%\n"
        f"**来源**：{top['source']}（第 {top['chunkIndex']} 段）\n\n"
        f"> 提示：上述回答基于本地资料检索生成。配置 LLM API 后可获得更深入的分析。"
    )
    return {
        "answer": answer,
        "citations": citations,
        "retrieved": retrieved,
    }


GRAPH_TEMPLATES = {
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
    "machine_learning": {
        "label": "机器学习知识图谱",
        "node_types": ["problem", "model_architecture", "training_method", "evaluation", "optimization", "application"],
        "relation_types": ["solves", "trained_with", "evaluated_by", "optimized_by", "applied_to", "compared_with", "depends_on"],
        "default_relation": "solves",
        "depth_profile": ["problem", "model_architecture", "training_method", "evaluation", "optimization", "application"],
        "path_skeleton": "问题定义 -> 模型架构 -> 训练方法 -> 评估指标 -> 优化策略 -> 应用场景",
        "entity_types": ["问题类型", "模型名称", "训练算法", "评估指标", "优化器"],
    },
}

GRAPH_MODE_ALIASES = {**{mode: mode for mode in GRAPH_TEMPLATES}, "auto": "auto"}

GRAPH_MODE_PATTERNS = {
    "algorithm_problem_solution": {
        "strong": [(r"\b复杂度\b", 3), (r"\bst表\b", 3), (r"\b线段树\b", 3), (r"\brmq\b", 3), (r"\b前缀和\b", 2)],
        "medium": [(r"稀疏表", 2), (r"树状数组", 2), (r"静态区间", 2), (r"二分查找", 2), (r"动态规划", 2), (r"贪心", 2)],
        "weak": [(r"算法", 1), (r"数据结构", 1), (r"时间复杂度", 1)],
    },
    "systems_layered": {
        "strong": [(r"\bmmu\b", 3), (r"\b虚拟内存\b", 3), (r"\b缺页", 3), (r"\b页表\b", 3), (r"\bcsapp\b", 3)],
        "medium": [(r"指针", 2), (r"内核", 2), (r"操作系统", 2), (r"地址翻译", 2), (r"缓存", 2), (r"中断", 2)],
        "weak": [(r"操作系统", 1), (r"硬件", 1), (r"内存", 1)],
    },
    "fullstack_component_dependency": {
        "strong": [(r"next\.js", 3), (r"server component", 3), (r"prisma", 3), (r"tailwind", 3), (r"react", 2)],
        "medium": [(r"route handler", 2), (r"api", 2), (r"database", 2), (r"supabase", 2), (r"vercel", 2)],
        "weak": [(r"全栈", 1), (r"前端", 1), (r"后端", 1), (r"部署", 1)],
    },
    "machine_learning": {
        "strong": [(r"神经网络", 3), (r"深度学习", 3), (r"transformer", 3), (r"\bgpt\b", 3), (r"梯度下降", 3)],
        "medium": [(r"损失函数", 2), (r"反向传播", 2), (r"卷积", 2), (r"\brnn\b", 2), (r"注意力", 2), (r"过拟合", 2)],
        "weak": [(r"机器学习", 1), (r"模型", 1), (r"训练", 1), (r"数据", 1)],
    },
}


def slugify_graph_name(name):
    return "node-" + re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "-", str(name or "").lower()).strip("-")


def graph_text_blob(kb):
    document_names = " ".join(doc.get("name", "") for doc in kb.get("documents", []))
    chunk_text = " ".join(chunk.get("text", "") for chunk in kb.get("chunks", []))
    return f"{document_names}\n{chunk_text}".lower()


def graph_template(mode):
    return GRAPH_TEMPLATES.get(mode, GRAPH_TEMPLATES["algorithm_problem_solution"])


def _mode_score_weighted(mode_key, text):
    patterns = GRAPH_MODE_PATTERNS.get(mode_key, {})
    total = 0
    for weight, group in [(3, patterns.get("strong", [])), (2, patterns.get("medium", [])), (1, patterns.get("weak", []))]:
        for pat, w in group:
            if re.search(pat, text, flags=re.IGNORECASE):
                total += weight * w
    return total


def detect_graph_mode(kb, requested_mode="auto"):
    requested = GRAPH_MODE_ALIASES.get(str(requested_mode or "auto"), "auto")
    if requested != "auto":
        return {
            "mode": requested,
            "label": graph_template(requested)["label"],
            "strategy": "manual_override",
            "scores": {},
            "confidence": 1.0,
            "reason": f"Forced to {requested}.",
        }

    text = graph_text_blob(kb)
    scores = {}
    total_score = 0
    for mode_key in GRAPH_MODE_PATTERNS:
        s = _mode_score_weighted(mode_key, text)
        scores[mode_key] = s
        total_score += s

    if not scores:
        mode = "algorithm_problem_solution"
        return {
            "mode": mode, "label": graph_template(mode)["label"],
            "strategy": "auto_detected", "scores": scores, "confidence": 0.0,
            "reason": "No pattern matched; fallback to algorithm mode.",
        }

    mode = max(scores, key=lambda item: scores[item])
    top_score = scores[mode]
    second_score = sorted(scores.values(), reverse=True)[1] if len(scores) > 1 else 0
    confidence = round(top_score / max(1, total_score), 3) if total_score else 0.0
    margin = round(top_score / max(1, second_score), 2) if second_score else 99.0

    if top_score == 0:
        mode = "algorithm_problem_solution"
        confidence = 0.0

    return {
        "mode": mode,
        "label": graph_template(mode)["label"],
        "strategy": "auto_detected",
        "scores": scores,
        "confidence": confidence,
        "margin": margin,
        "reason": (
            f"Detected {mode} (score={top_score}, confidence={confidence}, margin={margin}x)."
        ),
    }


def chunk_ids_for_aliases(kb, aliases, limit=4):
    lowered_aliases = [str(alias).lower() for alias in aliases if alias]
    ids = []
    for chunk in kb.get("chunks", []):
        text = str(chunk.get("text", "")).lower()
        if any(alias in text for alias in lowered_aliases):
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


def _learning_route_for_algorithm(graph):
    node_map = _graph_node_map(graph)
    scenario = _find_node(graph, preferred_types=["scenario"])
    thinking = _find_node(graph, preferred_names=["静态预处理 + 常数时间查询"], preferred_types=["thinking_model"])
    solutions = [node for node in graph.get("nodes", []) if node.get("type") == "solution"]
    implementations = [node for node in graph.get("nodes", []) if node.get("type") == "implementation"]
    complexity = _find_node(graph, preferred_names=["复杂度与适用边界"], preferred_types=["complexity_boundary"])

    preferred_names = ["ST表", "二维前缀和", "线段树"]
    ordered_solutions = []
    for name in preferred_names:
        for node in solutions:
            if node.get("name") == name and node not in ordered_solutions:
                ordered_solutions.append(node)
    for node in solutions:
        if node not in ordered_solutions:
            ordered_solutions.append(node)

    if not ordered_solutions:
        other_nodes = [node for node in graph.get("nodes", [])
                       if node.get("type") in ("solution", "thinking_model", "implementation")]
        ordered_solutions = other_nodes[:3]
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
    mode = graph.get("mode") or "algorithm_problem_solution"
    if mode == "systems_layered":
        return _learning_route_for_systems(graph)
    if mode == "fullstack_component_dependency":
        return _learning_route_for_fullstack(graph)
    return _learning_route_for_algorithm(graph)


def augment_graph_for_learning_route(graph, kb, context_coverage=None, context_batches=None, context_strategy=None):
    metadata = _default_context_metadata(kb, context_coverage=context_coverage, context_batches=context_batches, context_strategy=context_strategy)
    steps = graph.get("learningRoute") or []
    start_nodes = graph.get("startNodes") or []
    branch_groups = graph.get("branchGroups") or []
    progression_summary = graph.get("progressionSummary") or ""
    if not steps:
        steps, start_nodes, branch_groups, progression_summary = build_learning_route(graph, kb)
    return {
        **graph,
        "learningRoute": steps,
        "startNodes": start_nodes,
        "branchGroups": branch_groups,
        "progressionSummary": progression_summary,
        "contextCoverage": graph.get("contextCoverage") or metadata["contextCoverage"],
        "contextBatches": graph.get("contextBatches") or metadata["contextBatches"],
        "contextStrategy": graph.get("contextStrategy") or metadata["contextStrategy"],
    }


def _extract_concepts_from_kb(kb, limit=8):
    all_terms = Counter()
    for chunk in kb.get("chunks", []):
        all_terms.update(chunk.get("tokens", []))
    stop_filtered = [
        (term, count) for term, count in all_terms.most_common(50)
        if len(term) > 1 and term not in STOP_WORDS
    ]
    return [
        {"name": term, "frequency": count}
        for term, count in stop_filtered[:limit]
    ]


def _categorize_concept(name, kb):
    text = graph_text_blob(kb)
    if re.search(rf"\b{re.escape(name)}\b", text, flags=re.IGNORECASE):
        if re.search(r"(算法|复杂度|数据结构|排序|查找|图|树|搜索)", text):
            return "scenario"
        if re.search(r"(实现|代码|编程|语言|函数|类)", text):
            return "implementation"
        if re.search(r"(优化|改进|对比|替代)", text):
            return "solution"
    return "thinking_model"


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
    concepts = _extract_concepts_from_kb(kb, 6)
    for concept in concepts:
        cname = concept["name"]
        if cname not in {node["name"] for node in nodes}:
            ctype = _categorize_concept(cname, kb)
            nodes.append(
                make_graph_node(
                    kb,
                    cname,
                    ctype,
                    aliases=[cname],
                    summary=f"{cname} 是资料中出现 {concept['frequency']} 次的关键概念。",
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


def _systems_graph(kb):
    nodes = unique_graph_nodes(
        [
            make_graph_node(kb, "C语言指针", "language_abstraction", aliases=["c 语言指针", "c语言指针", "pointer"]),
            make_graph_node(kb, "虚拟内存", "kernel", aliases=["虚拟内存", "virtual memory"]),
            make_graph_node(kb, "MMU", "hardware", aliases=["mmu", "内存管理单元"]),
            make_graph_node(kb, "缺页异常", "mechanism", aliases=["缺页异常", "page fault"]),
        ]
    )
    links = unique_graph_links(
        [
            make_graph_link("C语言指针", "虚拟内存", "maps_to", "地址映射"),
            make_graph_link("MMU", "虚拟内存", "implements", "硬件实现"),
            make_graph_link("虚拟内存", "缺页异常", "triggers", "触发"),
        ]
    )
    return links, nodes


def _fullstack_graph(kb):
    nodes = unique_graph_nodes(
        [
            make_graph_node(kb, "Server Component", "entry_component", aliases=["server component", "next.js", "nextjs"]),
            make_graph_node(kb, "Prisma", "data_access", aliases=["prisma"]),
            make_graph_node(kb, "Route Handler API", "service_api", aliases=["route handler", "api"]),
            make_graph_node(kb, "Tailwind CSS", "styling", aliases=["tailwind", "tailwind css"]),
        ]
    )
    links = unique_graph_links(
        [
            make_graph_link("Server Component", "Prisma", "fetches_data_with", "数据获取"),
            make_graph_link("Server Component", "Tailwind CSS", "styled_by", "样式"),
            make_graph_link("Server Component", "Route Handler API", "calls", "调用"),
        ]
    )
    return links, nodes


def _ml_graph(kb):
    text = graph_text_blob(kb)
    concepts = _extract_concepts_from_kb(kb, 10)
    nodes = [
        make_graph_node(kb, "问题定义", "problem", aliases=["问题", "场景", "需求"],
                        summary="明确机器学习要解决什么问题。"),
        make_graph_node(kb, "模型选择", "model_architecture", aliases=["模型", "架构", "网络"],
                        summary="根据问题选择合适的模型架构。"),
    ]
    seen_names = {node["name"] for node in nodes}
    for concept in concepts:
        cname = concept["name"]
        if cname in seen_names:
            continue
        seen_names.add(cname)
        nodes.append(make_graph_node(kb, cname, "application",
                      aliases=[cname],
                      summary=f"{cname} 是资料中出现 {concept['frequency']} 次的关键概念。"))
    nodes = unique_graph_nodes(nodes)
    links = unique_graph_links([
        make_graph_link("问题定义", "模型选择", "solves", "定义问题"),
    ] + [
        make_graph_link("模型选择", concept["name"], "applied_to", "应用")
        for concept in concepts[:4]
    ])
    return links, nodes


def extract_graph(kb, graph_mode="auto"):
    detection = detect_graph_mode(kb, graph_mode)
    mode = detection["mode"]
    template = graph_template(mode)
    if mode == "systems_layered":
        links, nodes = _systems_graph(kb)
    elif mode == "fullstack_component_dependency":
        links, nodes = _fullstack_graph(kb)
    elif mode == "machine_learning":
        links, nodes = _ml_graph(kb)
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
    evidence = f"{question}\n{answer.get('answer', '')}\n" + "\n".join(chunk.get("text", "") for chunk in answer.get("retrieved", []))
    terms = set(tokenize(evidence))
    node_ids = [
        node["id"] for node in graph["nodes"]
        if node["name"] in terms or any(keyword in terms for keyword in (node.get("keywords") or []))
    ][:8]
    return {
        "focusNodeId": node_ids[0] if node_ids else (graph["nodes"][0]["id"] if graph["nodes"] else ""),
        "nodeIds": node_ids,
        "linkIds": [link["id"] for link in graph["links"] if link["source"] in node_ids and link["target"] in node_ids],
        "explanation": f"已高亮 {len(node_ids)} 个与当前问答相关的知识节点。",
    }


def graph_stats(graph):
    nodes = graph.get("nodes", [])
    links = graph.get("links", [])
    total_nodes = len(nodes)
    total_links = len(links)
    density = round((2 * total_links) / max(1, total_nodes * (total_nodes - 1)), 4)
    node_types = {}
    for node in nodes:
        t = node.get("type", "unknown")
        node_types[t] = node_types.get(t, 0) + 1
    avg_degree = round((2 * total_links) / max(1, total_nodes), 2)
    max_symbol_size = max((node.get("symbolSize", 0) for node in nodes), default=0)
    return {
        "totalNodes": total_nodes,
        "totalLinks": total_links,
        "density": density,
        "averageDegree": avg_degree,
        "nodeTypeDistribution": node_types,
        "maxNodeSize": max_symbol_size,
        "mode": graph.get("mode"),
        "modeLabel": graph.get("modeLabel"),
    }


def identify_key_concepts(graph, top_n=5):
    nodes = graph.get("nodes", [])
    links = graph.get("links", [])
    total_links = len(links)
    total_nodes = len(nodes)
    degree = {}
    for link in links:
        s, t = link.get("source"), link.get("target")
        degree[s] = degree.get(s, 0) + 1
        degree[t] = degree.get(t, 0) + 1
    ranked = sorted(degree.items(), key=lambda x: x[1], reverse=True)
    node_map = {node["id"]: node for node in nodes}
    return [
        {
            "nodeId": node_id,
            "name": node_map.get(node_id, {}).get("name", node_id),
            "type": node_map.get(node_id, {}).get("type", ""),
            "degree": deg,
            "isHub": deg >= max(3, total_links // max(1, total_nodes)),
        }
        for node_id, deg in ranked[:top_n]
    ]


def detect_knowledge_gaps(graph, mastery_threshold=0.6):
    nodes = graph.get("nodes", [])
    links = graph.get("links", [])
    node_map = {node["id"]: node for node in nodes}
    weak_nodes = [node for node in nodes if node.get("mastery", 1.0) < mastery_threshold]
    gaps = []
    for node in weak_nodes:
        prerequisites = [
            link.get("source") for link in links
            if link.get("target") == node["id"] and link.get("type") in ("depends_on", "applies_to", "implements")
        ]
        gap = {
            "nodeId": node["id"],
            "name": node.get("name", ""),
            "mastery": node.get("mastery", 0),
            "missingPrerequisites": [
                {
                    "nodeId": pid,
                    "name": node_map.get(pid, {}).get("name", pid),
                    "mastery": node_map.get(pid, {}).get("mastery", 1.0),
                }
                for pid in prerequisites
                if node_map.get(pid, {}).get("mastery", 1.0) < mastery_threshold
            ],
        }
        gaps.append(gap)
    return {
        "totalNodes": len(nodes),
        "weakNodes": len(weak_nodes),
        "weakRate": round(len(weak_nodes) / max(1, len(nodes)), 2),
        "gaps": gaps,
    }


def generate_graph_narrative(graph):
    mode = graph.get("modeLabel") or graph.get("mode") or "知识"
    stats = graph_stats(graph)
    key_concepts = identify_key_concepts(graph, 3)
    gap_report = detect_knowledge_gaps(graph)
    parts = [
        f"## {mode}概览",
        f"图谱包含 {stats['totalNodes']} 个知识点，{stats['totalLinks']} 条关系连线。",
        f"平均关联度为 {stats['averageDegree']}，图谱密度为 {stats['density']}。",
    ]
    if key_concepts:
        parts.append("核心枢纽节点：")
        for kc in key_concepts:
            parts.append(f"- **{kc['name']}**（{kc['type']}）：关联度 {kc['degree']}{' 🔗 枢纽节点' if kc['isHub'] else ''}")
    parts.append(f"学习路线骨架：{graph.get('metadata', {}).get('pathSkeleton', '未设定')}")
    if graph.get("progressionSummary"):
        parts.append(f"路线概览：{graph['progressionSummary']}")
    if gap_report["weakNodes"]:
        parts.append(f"⚠️ 存在 {gap_report['weakNodes']} 个薄弱节点（掌握度 < 60%），建议优先补强。")
    else:
        parts.append("✅ 当前无薄弱节点，知识结构健康。")
    return "\n\n".join(parts)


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

