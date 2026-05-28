import threading

from knowbook_api.llm_client import LLMClient
from knowbook_api.ragflow_client import RAGFlowClient, RAGFlowError
from ragflow_mock import (
    augment_graph_for_learning_route,
    build_knowledge_base,
    build_semantic_knowledge_base,
    detect_graph_mode,
    extract_graph,
    generate_exercises,
    graph_template,
    grade_exercises,
    highlight_path,
    retrieve_chunks,
)
from knowbook_api.serializers import serialize_chunk


def _empty_ai_state():
    return {
        "summary": {},
        "keywordIndex": [],
        "qaPairs": [],
        "nodeExplanations": {},
        "aiStatus": {"enabled": False, "engine": "local", "message": "LLM is not configured."},
        "chunkingMode": "local_fallback",
        "ragflow": {"enabled": False, "ready": True, "status": "disabled", "documentIds": [], "error": None},
    }


_state_lock = threading.Lock()
STATE = {"kb": build_knowledge_base(), **_empty_ai_state()}
STATE["graph"] = extract_graph(STATE["kb"])


def get_state():
    """获取当前状态的线程安全快照。"""
    with _state_lock:
        return dict(STATE)


def update_state(updates):
    """线程安全地更新状态。"""
    with _state_lock:
        STATE.update(updates)


def insert_node_explanation(node_id, explanation):
    """线程安全地插入一条节点解释。"""
    with _state_lock:
        explanations = STATE.get("nodeExplanations", {})
        explanations[node_id] = explanation
        STATE["nodeExplanations"] = explanations


def get_ragflow_client():
    return RAGFlowClient.from_env()


def get_llm_client():
    return LLMClient.from_env()


def first_sentences(kb, limit=5):
    sentences = []
    for chunk in kb.get("chunks", []):
        for sentence in str(chunk.get("text", "")).replace("\n", " ").split("。"):
            sentence = sentence.strip()
            if sentence:
                sentences.append(sentence + "。")
            if len(sentences) >= limit:
                return sentences
    return sentences


def fallback_summary(kb):
    points = first_sentences(kb, 4)
    return {
        "title": "本地知识库摘要",
        "overview": points[0] if points else "当前知识库还没有可总结的资料。",
        "keyPoints": points,
        "studyAdvice": ["先阅读核心概念，再结合问答和练习检查理解。"],
    }


def fallback_keyword_index(kb, graph):
    index = []
    for node in graph.get("nodes", [])[:12]:
        chunk_ids = node.get("sourceChunkIds") or [
            chunk.get("id")
            for chunk in kb.get("chunks", [])
            if node.get("name", "").lower() in str(chunk.get("text", "")).lower()
        ][:3]
        index.append({
            "keyword": node.get("name", ""),
            "explanation": node.get("summary") or f"{node.get('name', '该知识点')} 是当前资料中的高频知识点。",
            "chunkIds": [cid for cid in chunk_ids if cid],
            "nodeIds": [node.get("id", "")],
        })
    return index


def fallback_qa_pairs(kb):
    pairs = []
    for index, chunk in enumerate(kb.get("chunks", [])[:5], 1):
        preview = str(chunk.get("text", ""))[:120]
        pairs.append({"question": f"资料片段 {index} 的核心内容是什么？", "answer": preview, "chunkIds": [chunk.get("id", "")]})
    return pairs


def build_kb_with_optional_semantic_chunks(documents, chunk_options, llm_client):
    local_kb = build_knowledge_base(documents, **chunk_options)
    if not llm_client or not hasattr(llm_client, "generate_semantic_knowledge_base"):
        return local_kb, "local_fallback", None
    try:
        semantic = llm_client.generate_semantic_knowledge_base(documents, chunk_options) or {}
        semantic_chunks = semantic.get("chunks") or []
        if not semantic_chunks:
            return local_kb, "local_fallback", "LLM semantic chunking returned no chunks."
        return build_semantic_knowledge_base(documents, semantic_chunks, chunk_options), "llm_semantic", None
    except RAGFlowError as error:
        return local_kb, "local_fallback", str(error)
    except Exception as error:
        return local_kb, "local_fallback", f"LLM semantic chunking failed: {error}"


def normalize_graph(graph, kb, fallback_graph):
    graph = graph if isinstance(graph, dict) and graph.get("nodes") else fallback_graph
    mode = graph.get("mode") or fallback_graph.get("mode") or detect_graph_mode(kb, "auto").get("mode")
    detection = graph.get("detection") or fallback_graph.get("detection") or detect_graph_mode(kb, mode)
    template = graph_template(mode)
    allowed_node_types = template["node_types"]
    allowed_relation_types = template["relation_types"]

    normalized_nodes = []
    for index, node in enumerate(graph.get("nodes", [])):
        node_id = node.get("id") or f"node-{index + 1}"
        name = node.get("name") or node_id
        source_ids = node.get("sourceChunkIds") or [
            chunk.get("id") for chunk in kb.get("chunks", []) if name.lower() in str(chunk.get("text", "")).lower()
        ][:3]
        node_type = node.get("type") or node.get("category") or allowed_node_types[0]
        if node_type not in allowed_node_types:
            node_type = allowed_node_types[0]
        normalized_nodes.append({
            **node,
            "id": node_id,
            "name": name,
            "type": node_type,
            "level": int(node.get("level") or min(5, index // 3 + 1)),
            "summary": node.get("summary") or f"{name} is a graph node extracted from the uploaded material.",
            "keywords": node.get("keywords") or [name],
            "sourceChunkIds": [cid for cid in source_ids if cid],
            "importance": float(node.get("importance") or node.get("value") or 1),
            "category": node_type,
            "learningGoal": node.get("learningGoal") or f"Understand how {name} fits into the current graph template.",
            "suggestedQuestions": node.get("suggestedQuestions") or [f"What should you compare with {name}?"],
            "symbolSize": node.get("symbolSize") or min(72, 34 + int(float(node.get("importance") or 1) * 14)),
            "metadata": node.get("metadata") or {},
        })
    known_ids = {node["id"] for node in normalized_nodes}
    normalized_links = []
    for index, link in enumerate(graph.get("links", [])):
        source = link.get("source")
        target = link.get("target")
        if source not in known_ids or target not in known_ids:
            continue
        link_type = link.get("type") if link.get("type") in allowed_relation_types else template["default_relation"]
        normalized_links.append({
            **link,
            "id": link.get("id") or f"edge-{index + 1}",
            "source": source,
            "target": target,
            "type": link_type,
            "label": link.get("label") or link.get("value") or link_type,
            "value": link.get("value") or link.get("label") or link_type,
            "weight": float(link.get("weight") or 1),
            "reason": link.get("reason") or "",
            "metadata": link.get("metadata") or {},
        })
    depth_profile = graph.get("depthProfile") or [
        item for item in template["depth_profile"] if any(node.get("type") == item for node in normalized_nodes)
    ] or template["depth_profile"]
    categories = graph.get("categories") or [{"name": name} for name in template["node_types"]]
    metadata = {
        "pathSkeleton": template["path_skeleton"],
        "ragflowGuidance": {
            "entityTypes": template["entity_types"],
            "relationDictionary": template["relation_types"],
        },
    }
    metadata.update(graph.get("metadata") or {})
    normalized = {
        **graph,
        "mode": mode,
        "modeLabel": template["label"],
        "detection": detection,
        "allowedNodeTypes": allowed_node_types,
        "allowedRelationTypes": allowed_relation_types,
        "categories": categories,
        "nodes": normalized_nodes,
        "links": normalized_links,
        "depthProfile": depth_profile,
        "metadata": metadata,
    }
    return augment_graph_for_learning_route(
        normalized,
        kb,
        context_coverage=graph.get("contextCoverage"),
        context_batches=graph.get("contextBatches"),
        context_strategy=graph.get("contextStrategy"),
    )


def apply_ai_enrichment(kb, local_graph, llm_client=None, semantic_error=None):
    graph = normalize_graph(local_graph, kb, local_graph)
    fallback = {
        "summary": fallback_summary(kb),
        "keywordIndex": fallback_keyword_index(kb, graph),
        "qaPairs": fallback_qa_pairs(kb),
        "graph": graph,
        "aiStatus": {"enabled": False, "engine": "local", "message": "LLM is not configured."},
    }
    if semantic_error:
        return {**fallback, "aiStatus": {"enabled": False, "engine": "local", "error": semantic_error}}
    if not llm_client:
        return fallback
    try:
        graph_template_payload = {
            "mode": graph.get("mode"),
            "modeLabel": graph.get("modeLabel"),
            "allowedNodeTypes": graph.get("allowedNodeTypes"),
            "allowedRelationTypes": graph.get("allowedRelationTypes"),
            "pathSkeleton": (graph.get("metadata") or {}).get("pathSkeleton"),
        }
        route_summary = None
        if hasattr(llm_client, "summarize_graph_context_batches") and hasattr(llm_client, "generate_knowledge_enrichment_from_route_summary"):
            try:
                route_summary = llm_client.summarize_graph_context_batches(
                    kb,
                    graph_mode=graph.get("mode"),
                    graph_template=graph_template_payload,
                ) or {}
            except TypeError:
                route_summary = llm_client.summarize_graph_context_batches(kb) or {}
            try:
                enrichment = llm_client.generate_knowledge_enrichment_from_route_summary(
                    kb,
                    route_summary,
                    graph_mode=graph.get("mode"),
                    graph_template=graph_template_payload,
                ) or {}
            except TypeError:
                enrichment = llm_client.generate_knowledge_enrichment_from_route_summary(kb, route_summary) or {}
        else:
            try:
                enrichment = llm_client.generate_knowledge_enrichment(
                    kb,
                    graph_mode=graph.get("mode"),
                    graph_template=graph_template_payload,
                ) or {}
            except TypeError:
                enrichment = llm_client.generate_knowledge_enrichment(kb) or {}
        enriched_graph = normalize_graph(enrichment.get("graph"), kb, graph)
        if route_summary:
            enriched_graph = augment_graph_for_learning_route(
                enriched_graph,
                kb,
                context_coverage=route_summary.get("contextCoverage"),
                context_batches=route_summary.get("contextBatches"),
                context_strategy=route_summary.get("contextStrategy"),
            )
        return {
            "summary": enrichment.get("summary") or fallback["summary"],
            "keywordIndex": enrichment.get("keywordIndex") or fallback_keyword_index(kb, enriched_graph),
            "qaPairs": enrichment.get("qaPairs") or fallback["qaPairs"],
            "graph": enriched_graph,
            "aiStatus": {"enabled": True, "engine": "llm", "message": "Knowledge enrichment generated by LLM."},
        }
    except RAGFlowError as error:
        return {**fallback, "aiStatus": {"enabled": False, "engine": "local", "error": str(error)}}


def find_graph_node(node_id):
    for node in STATE.get("graph", {}).get("nodes", []):
        if node.get("id") == node_id:
            return node
    return None


def graph_neighbors(node_id):
    graph_data = STATE.get("graph", {})
    node_by_id = {node.get("id"): node for node in graph_data.get("nodes", [])}
    neighbors = []
    for link in graph_data.get("links", []):
        if link.get("source") == node_id and link.get("target") in node_by_id:
            neighbors.append({"node": node_by_id[link["target"]], "link": link})
        if link.get("target") == node_id and link.get("source") in node_by_id:
            neighbors.append({"node": node_by_id[link["source"]], "link": link})
    return neighbors


def _compact_graph_node(node):
    if not node:
        return None
    return {
        "id": node.get("id", ""),
        "name": node.get("name", ""),
        "type": node.get("type", ""),
        "category": node.get("category", ""),
        "summary": node.get("summary", ""),
    }


def roadmap_context_for_node(node_id):
    graph_data = STATE.get("graph", {})
    node_by_id = {node.get("id"): node for node in graph_data.get("nodes", []) if node.get("id")}
    roadmap = graph_data.get("roadmap") or {}
    roadmap_nodes = roadmap.get("nodes") or []
    roadmap_entry = next((item for item in roadmap_nodes if item.get("nodeId") == node_id), None) or {
        "nodeId": node_id,
        "prerequisiteNodeIds": [],
        "directPrerequisiteNodeIds": [],
        "nextNodeId": None,
    }
    prerequisite_nodes = [
        _compact_graph_node(node_by_id.get(item))
        for item in roadmap_entry.get("prerequisiteNodeIds", [])
    ]
    direct_prerequisite_nodes = [
        _compact_graph_node(node_by_id.get(item))
        for item in roadmap_entry.get("directPrerequisiteNodeIds", [])
    ]
    return {
        "sourceNode": _compact_graph_node(node_by_id.get(roadmap.get("sourceNodeId"))),
        "roadmapNode": roadmap_entry,
        "prerequisiteNodes": [node for node in prerequisite_nodes if node],
        "directPrerequisiteNodes": [node for node in direct_prerequisite_nodes if node],
        "recommendedNextNode": _compact_graph_node(node_by_id.get(roadmap_entry.get("nextNodeId"))),
    }


def chunks_for_node(node):
    chunk_ids = set(node.get("sourceChunkIds") or [])
    chunks = [chunk for chunk in STATE.get("kb", {}).get("chunks", []) if chunk.get("id") in chunk_ids]
    if not chunks:
        name = str(node.get("name", "")).lower()
        chunks = [chunk for chunk in STATE.get("kb", {}).get("chunks", []) if name and name in str(chunk.get("text", "")).lower()]
    return [serialize_chunk(chunk) for chunk in chunks[:6]]


def graph_path_context(node_id):
    graph_data = STATE.get("graph", {})
    incoming = [link for link in graph_data.get("links", []) if link.get("target") == node_id]
    outgoing = [link for link in graph_data.get("links", []) if link.get("source") == node_id]
    return {
        "incoming": incoming[:6],
        "outgoing": outgoing[:6],
        "depthProfile": graph_data.get("depthProfile", []),
        "roadmap": roadmap_context_for_node(node_id),
    }


def fallback_node_explanation(node, chunks):
    roadmap = roadmap_context_for_node(node.get("id"))
    prerequisite_names = [item.get("name") for item in roadmap["prerequisiteNodes"] if item.get("name")]
    next_node = roadmap.get("recommendedNextNode")
    learning_path = [*prerequisite_names, node.get("name", "")]
    if next_node and next_node.get("name"):
        learning_path.append(next_node["name"])
    return {
        "nodeId": node.get("id", ""),
        "title": node.get("name", "知识点讲解"),
        "explanation": node.get("summary") or f"{node.get('name', '该知识点')} 是当前知识库中的相关概念。",
        "knowledgeBaseGrounding": "；".join(chunk.get("text", "")[:120] for chunk in chunks[:2]),
        "modelExpansion": "",
        "learningPath": learning_path,
        "prerequisiteNodes": roadmap["prerequisiteNodes"],
        "directPrerequisiteNodes": roadmap["directPrerequisiteNodes"],
        "recommendedNextNode": next_node,
        "examples": [],
        "pitfalls": ["只记住术语名称，但没有回到原文片段确认上下文。"],
        "relatedConcepts": [item["node"].get("name") for item in graph_neighbors(node.get("id"))[:5]],
        "commonMistakes": ["只记住术语名称，但没有回到原文片段确认上下文。"],
        "suggestedQuestions": [f"{node.get('name', '这个知识点')} 和哪些概念有关？"],
        "citations": [
            {
                "source": chunk.get("source"),
                "page": chunk.get("page", 1),
                "chunkIndex": chunk.get("chunkIndex", 1),
                "quote": chunk.get("text", "")[:140],
            }
            for chunk in chunks[:3]
        ],
    }


def graph_context_for_answer(question, retrieved):
    evidence = f"{question}\n" + "\n".join(chunk.get("text", "") for chunk in retrieved)
    matched_nodes = []
    for node in STATE.get("graph", {}).get("nodes", []):
        name = node.get("name", "")
        if name and (name in evidence or any(keyword in evidence for keyword in node.get("keywords", []))):
            matched_nodes.append(node)
    return {
        "nodes": matched_nodes[:8],
        "depthProfile": STATE.get("graph", {}).get("depthProfile", []),
        "links": STATE.get("graph", {}).get("links", [])[:20],
    }
