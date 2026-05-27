import json
import re

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from knowbook_api.llm_client import LLMClient
from knowbook_api.ragflow_client import RAGFlowClient, RAGFlowError
from ragflow_mock import (
    GRAPH_MODE_ALIASES,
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


def _empty_ai_state():
    return {
        "summary": {},
        "keywordIndex": [],
        "qaPairs": [],
        "nodeExplanations": {},
        "aiStatus": {"enabled": False, "engine": "local", "message": "LLM is not configured."},
        "chunkingMode": "local_fallback",
    }


STATE = {"kb": build_knowledge_base(), **_empty_ai_state()}
STATE["graph"] = extract_graph(STATE["kb"])


def get_ragflow_client():
    return RAGFlowClient.from_env()


def get_llm_client():
    return LLMClient.from_env()


def cors_middleware(get_response):
    def middleware(request):
        response = JsonResponse({"ok": True}) if request.method == "OPTIONS" else get_response(request)
        origin = request.headers.get("Origin")
        response["Access-Control-Allow-Origin"] = origin or "*"
        response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type"
        response["Vary"] = "Origin"
        return response

    return middleware


def parse_json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return {}


def parse_chunk_options(payload):
    return {"chunk_size": payload.get("chunkSize"), "overlap": payload.get("overlap")}


def parse_graph_mode(payload):
    requested = str(payload.get("graphMode") or "auto").strip()
    return requested if requested in GRAPH_MODE_ALIASES else "auto"


def serialize_chunk(chunk):
    return {
        "id": chunk.get("id"),
        "title": chunk.get("title"),
        "concepts": chunk.get("concepts", []),
        "purpose": chunk.get("purpose", ""),
        "difficulty": chunk.get("difficulty", ""),
        "source": chunk.get("source"),
        "page": chunk.get("page", 1),
        "chunkIndex": chunk.get("chunkIndex", 1),
        "text": chunk.get("text", ""),
        "tokens": chunk.get("tokens", [])[:20],
    }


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


def _clean_markdown_block(text):
    value = str(text or "").strip()
    return value or "None."


def _markdown_bullets(items, empty_text):
    values = [str(item).strip() for item in (items or []) if str(item).strip()]
    if not values:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in values)


def _normalize_summary_markdown_item(text):
    value = str(text or "").replace("\r\n", "\n").strip()
    if not value:
        return ""
    value = re.sub(r"\s+(#{1,6}\s+)", r"\n\n\1", value)
    value = re.sub(r"([:：。；])\s+(-\s+)", r"\1\n\2", value)
    return value.strip()


def _markdown_summary_sections(items, empty_text):
    values = [_normalize_summary_markdown_item(item) for item in (items or [])]
    values = [item for item in values if item]
    if not values:
        return f"- {empty_text}"

    blocks = []
    for item in values:
        if "\n" in item or re.search(r"(^|\n)(#{1,6}\s+|-\s+|\d+\.\s+)", item):
            blocks.append(item)
        else:
            blocks.append(f"- {item}")
    return "\n\n".join(blocks)


def build_summary_markdown(summary):
    data = summary if isinstance(summary, dict) else {}
    title = str(data.get("title") or "Structured Summary").strip()
    overview = _clean_markdown_block(data.get("overview") or data.get("description"))
    key_points = _markdown_summary_sections(data.get("keyPoints") or data.get("points"), "No key points returned.")
    advice = _markdown_summary_sections(data.get("studyAdvice") or data.get("advice"), "Review the graph and ask follow-up questions.")
    return "\n\n".join(
        [
            f"# {title}",
            overview,
            "## Key Points",
            key_points,
            "## Study Advice",
            advice,
        ]
    )


def build_answer_markdown(answer):
    data = answer if isinstance(answer, dict) else {}
    main_answer = _clean_markdown_block(data.get("answer") or data.get("fromKnowledgeBase") or data.get("modelSupplement"))
    kb_grounding = _clean_markdown_block(data.get("fromKnowledgeBase"))
    model_supplement = _clean_markdown_block(data.get("modelSupplement"))
    related_nodes = _markdown_bullets(data.get("relatedGraphNodes"), "No related graph nodes.")
    return "\n\n".join(
        [
            "## Answer",
            main_answer,
            "## Knowledge Base Evidence",
            kb_grounding,
            "## Model Supplement",
            model_supplement,
            "## Related Graph Nodes",
            related_nodes,
        ]
    )


def fallback_keyword_index(kb, graph):
    index = []
    for node in graph.get("nodes", [])[:12]:
        chunk_ids = node.get("sourceChunkIds") or [
            chunk["id"]
            for chunk in kb.get("chunks", [])
            if node.get("name", "").lower() in str(chunk.get("text", "")).lower()
        ][:3]
        index.append({
            "keyword": node.get("name", ""),
            "explanation": node.get("summary") or f"{node.get('name', '该知识点')} 是当前资料中的高频知识点。",
            "chunkIds": chunk_ids,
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
    normalized_nodes = []
    for index, node in enumerate(graph.get("nodes", [])):
        node_id = node.get("id") or f"node-{index + 1}"
        name = node.get("name") or node_id
        source_ids = node.get("sourceChunkIds") or [
            chunk["id"] for chunk in kb.get("chunks", []) if name.lower() in str(chunk.get("text", "")).lower()
        ][:3]
        node_type = node.get("type") or node.get("category") or "core"
        normalized_nodes.append({
            **node,
            "id": node_id,
            "name": name,
            "type": node_type,
            "level": int(node.get("level") or min(4, index // 4 + 1)),
            "summary": node.get("summary") or f"{name} 是当前资料中的知识点。",
            "keywords": node.get("keywords") or [name],
            "sourceChunkIds": source_ids,
            "importance": float(node.get("importance") or node.get("value") or 1),
            "category": node.get("category") or node_type,
            "learningGoal": node.get("learningGoal") or f"理解 {name} 的含义和使用场景。",
            "suggestedQuestions": node.get("suggestedQuestions") or [f"{name} 可以延伸到哪些问题？"],
            "symbolSize": node.get("symbolSize") or min(72, 34 + int(float(node.get("importance") or 1) * 14)),
        })
    known_ids = {node["id"] for node in normalized_nodes}
    normalized_links = []
    for index, link in enumerate(graph.get("links", [])):
        source = link.get("source")
        target = link.get("target")
        if source not in known_ids or target not in known_ids:
            continue
        link_type = link.get("type") if link.get("type") in LAYERED_LINK_TYPES else "related"
        normalized_links.append({
            **link,
            "id": link.get("id") or f"edge-{index + 1}",
            "source": source,
            "target": target,
            "type": link_type,
            "label": link.get("label") or link.get("value") or "相关",
            "value": link.get("value") or link.get("label") or "相关",
            "weight": float(link.get("weight") or 1),
            "reason": link.get("reason") or "",
        })
    depth_profile = graph.get("depthProfile") or [
        item for item in LAYERED_NODE_TYPES if any(node.get("type") == item for node in normalized_nodes)
    ]
    categories = graph.get("categories") or [{"name": name} for name in LAYERED_NODE_TYPES]
    return {**graph, "categories": categories, "nodes": normalized_nodes, "links": normalized_links, "depthProfile": depth_profile}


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
        enrichment = llm_client.generate_knowledge_enrichment(kb) or {}
        enriched_graph = normalize_graph(enrichment.get("graph"), kb, graph)
        return {
            "summary": enrichment.get("summary") or fallback["summary"],
            "keywordIndex": enrichment.get("keywordIndex") or fallback_keyword_index(kb, enriched_graph),
            "qaPairs": enrichment.get("qaPairs") or fallback["qaPairs"],
            "graph": enriched_graph,
            "aiStatus": {"enabled": True, "engine": "llm", "message": "Knowledge enrichment generated by LLM."},
        }
    except RAGFlowError as error:
        return {**fallback, "aiStatus": {"enabled": False, "engine": "local", "error": str(error)}}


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
            chunk["id"] for chunk in kb.get("chunks", []) if name.lower() in str(chunk.get("text", "")).lower()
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
            "sourceChunkIds": source_ids,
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
    return {"incoming": incoming[:6], "outgoing": outgoing[:6], "depthProfile": graph_data.get("depthProfile", [])}


def fallback_node_explanation(node, chunks):
    return {
        "nodeId": node.get("id", ""),
        "title": node.get("name", "知识点讲解"),
        "explanation": node.get("summary") or f"{node.get('name', '该知识点')} 是当前知识库中的相关概念。",
        "knowledgeBaseGrounding": "；".join(chunk.get("text", "")[:120] for chunk in chunks[:2]),
        "modelExpansion": "",
        "learningPath": [node.get("name", "")],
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


def health(_request):
    ragflow_client = get_ragflow_client()
    llm_client = get_llm_client()
    if ragflow_client:
        engine = "KnowBook Django + RAGFlow API"
    elif llm_client:
        engine = "KnowBook Django + Semantic RAG + LLM"
    else:
        engine = "KnowBook Django + local fallback"
    return JsonResponse({"ok": True, "engine": engine, "ragflowConfigured": bool(ragflow_client), "llmConfigured": bool(llm_client)})


@csrf_exempt
def ingest(request):
    payload = parse_json_body(request)
    documents = payload.get("documents") or []
    chunk_options = parse_chunk_options(payload)
    requested_graph_mode = parse_graph_mode(payload)
    llm_client = get_llm_client()
    STATE["kb"], STATE["chunkingMode"], semantic_error = build_kb_with_optional_semantic_chunks(documents, chunk_options, llm_client)
    local_graph = extract_graph(STATE["kb"], graph_mode=requested_graph_mode)
    enrichment = apply_ai_enrichment(STATE["kb"], local_graph, llm_client=llm_client, semantic_error=semantic_error)
    STATE["graph"] = enrichment["graph"]
    STATE["summary"] = enrichment["summary"]
    STATE["keywordIndex"] = enrichment["keywordIndex"]
    STATE["qaPairs"] = enrichment["qaPairs"]
    STATE["nodeExplanations"] = {}
    STATE["aiStatus"] = enrichment["aiStatus"]
    client = get_ragflow_client()
    ragflow = {"enabled": False}
    if client:
        try:
            ragflow = {"enabled": True, **client.ingest_documents(documents)}
        except RAGFlowError as error:
            return JsonResponse({"ok": False, "error": str(error)}, status=502)
    return JsonResponse({
        "knowledgeBase": STATE["kb"],
        "chunkingMode": STATE["chunkingMode"],
        "graph": STATE["graph"],
        "summary": STATE["summary"],
        "summaryMd": build_summary_markdown(STATE["summary"]),
        "keywordIndex": STATE["keywordIndex"],
        "qaPairs": STATE["qaPairs"],
        "aiStatus": STATE["aiStatus"],
        "ragflow": ragflow,
    })


def graph(_request):
    return JsonResponse(STATE["graph"])


def summary(_request):
    summary_data = STATE.get("summary") or fallback_summary(STATE["kb"])
    return JsonResponse({"summary": summary_data, "summaryMd": build_summary_markdown(summary_data)})


def keywords(_request):
    return JsonResponse({"keywordIndex": STATE.get("keywordIndex") or fallback_keyword_index(STATE["kb"], STATE["graph"])})


def qa(_request):
    return JsonResponse({"qaPairs": STATE.get("qaPairs") or fallback_qa_pairs(STATE["kb"])})


@csrf_exempt
def ask(request):
    payload = parse_json_body(request)
    question = payload.get("question", "")
    llm_client = get_llm_client()
    if not llm_client:
        return JsonResponse({"ok": False, "error": "LLM is required for KnowBook API answers."}, status=503)
    retrieved = retrieve_chunks(STATE["kb"], question, top_k=6)
    if not retrieved:
        retrieved = [serialize_chunk(chunk) for chunk in STATE.get("kb", {}).get("chunks", [])[:3]]
    try:
        if hasattr(llm_client, "generate_grounded_answer"):
            answer = llm_client.generate_grounded_answer(question, retrieved, graph_context_for_answer(question, retrieved))
        else:
            answer = {
                "answer": llm_client.generate_answer(question, retrieved),
                "fromKnowledgeBase": "",
                "modelSupplement": "",
                "citations": [],
                "relatedGraphNodes": [],
                "engine": "llm_with_kb",
            }
    except RAGFlowError as error:
        return JsonResponse({"ok": False, "error": str(error)}, status=502)
    answer["engine"] = "llm_with_kb"
    answer.setdefault("citations", [
        {
            "source": chunk.get("source"),
            "page": chunk.get("page", 1),
            "chunkIndex": chunk.get("chunkIndex", 1),
            "score": chunk.get("score", 0),
            "quote": chunk.get("text", "")[:140],
        }
        for chunk in retrieved[:3]
    ])
    answer["answer"] = str(answer.get("answer") or answer.get("fromKnowledgeBase") or answer.get("modelSupplement") or "").strip()
    answer["answerMd"] = build_answer_markdown(answer)
    path = highlight_path(STATE["graph"], {"answer": answer.get("answer", ""), "retrieved": retrieved}, question)
    exercises = generate_exercises(STATE["graph"], path, 3)
    return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises})


@csrf_exempt
def graph_explain(request):
    payload = parse_json_body(request)
    node_id = payload.get("nodeId", "")
    if not node_id:
        return JsonResponse({"ok": False, "error": "nodeId is required"}, status=400)
    if node_id in STATE.get("nodeExplanations", {}):
        return JsonResponse(STATE["nodeExplanations"][node_id])
    node = find_graph_node(node_id)
    if not node:
        return JsonResponse({"ok": False, "error": "node not found"}, status=404)
    llm_client = get_llm_client()
    if not llm_client:
        return JsonResponse({"ok": False, "error": "LLM is required for graph explanations."}, status=503)
    chunks = chunks_for_node(node)
    try:
        try:
            explanation = llm_client.explain_graph_node(node, graph_neighbors(node_id), chunks, path_context=graph_path_context(node_id))
        except TypeError:
            explanation = llm_client.explain_graph_node(node, graph_neighbors(node_id), chunks)
    except RAGFlowError:
        explanation = fallback_node_explanation(node, chunks)
    explanation = {**fallback_node_explanation(node, chunks), **(explanation or {}), "nodeId": node_id}
    STATE["nodeExplanations"][node_id] = explanation
    return JsonResponse(explanation)


@csrf_exempt
def generate_practice(request):
    payload = parse_json_body(request)
    try:
        count = max(1, min(10, int(payload.get("count") or 5)))
    except (TypeError, ValueError):
        count = 5
    llm_client = get_llm_client()
    if llm_client:
        try:
            generated = llm_client.generate_practice_questions(STATE["kb"], STATE["graph"], count=count) or {}
            questions = generated.get("questions") or []
            if questions:
                return JsonResponse({"questions": questions[:count], "engine": "llm"})
        except RAGFlowError:
            pass
    path = {"nodeIds": [node.get("id") for node in STATE.get("graph", {}).get("nodes", [])]}
    questions = generate_exercises(STATE["graph"], path, count)
    return JsonResponse({"questions": questions, "engine": "local"})


@csrf_exempt
def grade_practice(request):
    payload = parse_json_body(request)
    exercises = payload.get("exercises") or []
    answers = payload.get("answers") or {}
    return JsonResponse(grade_exercises(exercises, answers))
