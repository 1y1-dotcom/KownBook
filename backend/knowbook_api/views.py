from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from ragflow_mock import extract_graph, generate_exercises, grade_exercises, highlight_path, retrieve_chunks
from knowbook_api.serializers import build_answer_markdown, build_summary_markdown, parse_chunk_options, parse_graph_mode, parse_json_body, serialize_chunk
from knowbook_api.services import (
    STATE,
    apply_ai_enrichment,
    build_kb_with_optional_semantic_chunks,
    chunks_for_node,
    fallback_keyword_index,
    fallback_node_explanation,
    fallback_qa_pairs,
    fallback_summary,
    find_graph_node,
    get_llm_client,
    get_ragflow_client,
    graph_context_for_answer,
    graph_neighbors,
    graph_path_context,
    update_state,
)
from knowbook_api.ragflow_client import RAGFlowError


def error_response(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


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
    if not documents:
        return error_response("documents array is required and must not be empty.")
    chunk_options = parse_chunk_options(payload)
    requested_graph_mode = parse_graph_mode(payload)
    llm_client = get_llm_client()
    kb, chunking_mode, semantic_error = build_kb_with_optional_semantic_chunks(documents, chunk_options, llm_client)
    local_graph = extract_graph(kb, graph_mode=requested_graph_mode)
    enrichment = apply_ai_enrichment(kb, local_graph, llm_client=llm_client, semantic_error=semantic_error)
    update_state({
        "kb": kb,
        "chunkingMode": chunking_mode,
        "graph": enrichment["graph"],
        "summary": enrichment["summary"],
        "keywordIndex": enrichment["keywordIndex"],
        "qaPairs": enrichment["qaPairs"],
        "nodeExplanations": {},
        "aiStatus": enrichment["aiStatus"],
    })
    client = get_ragflow_client()
    ragflow = {"enabled": False}
    if client:
        try:
            ragflow = {"enabled": True, **client.ingest_documents(documents)}
        except RAGFlowError as error:
            return error_response(str(error), status=502)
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
    question = str(payload.get("question", "")).strip()
    if not question:
        return error_response("question is required.")
    llm_client = get_llm_client()
    if not llm_client:
        return error_response("LLM is required for KnowBook API answers.", status=503)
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
        return error_response(str(error), status=502)
    if not isinstance(answer, dict):
        answer = {"answer": str(answer or ""), "fromKnowledgeBase": "", "modelSupplement": "", "citations": [], "relatedGraphNodes": [], "engine": "llm_with_kb"}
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
    answer["answer"] = (answer.get("answer") or answer.get("fromKnowledgeBase") or answer.get("modelSupplement") or "").strip()
    if not answer["answer"]:
        answer["answer"] = "资料中的证据不足以生成回答，请尝试更具体的问题。"
    answer["answerMd"] = build_answer_markdown(answer)
    path = highlight_path(STATE["graph"], {"answer": answer.get("answer", ""), "retrieved": retrieved}, question)
    exercises = generate_exercises(STATE["graph"], path, 3)
    return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises})


@csrf_exempt
def graph_explain(request):
    payload = parse_json_body(request)
    node_id = payload.get("nodeId", "")
    if not node_id:
        return error_response("nodeId is required")
    if node_id in STATE.get("nodeExplanations", {}):
        return JsonResponse(STATE["nodeExplanations"][node_id])
    node = find_graph_node(node_id)
    if not node:
        return error_response("node not found", status=404)
    llm_client = get_llm_client()
    if not llm_client:
        return error_response("LLM is required for graph explanations.", status=503)
    chunks = chunks_for_node(node)
    try:
        try:
            explanation = llm_client.explain_graph_node(node, graph_neighbors(node_id), chunks, path_context=graph_path_context(node_id))
        except TypeError:
            explanation = llm_client.explain_graph_node(node, graph_neighbors(node_id), chunks)
    except RAGFlowError:
        explanation = fallback_node_explanation(node, chunks)
    explanation = {**fallback_node_explanation(node, chunks), **(explanation or {}), "nodeId": node_id}
    from knowbook_api.services import insert_node_explanation

    insert_node_explanation(node_id, explanation)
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
