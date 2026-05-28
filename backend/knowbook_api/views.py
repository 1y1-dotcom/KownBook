from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from ragflow_mock import extract_graph, generate_exercises, grade_exercises, highlight_path, retrieve_chunks, tokenize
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
from knowbook_api.ragflow_client import RAGFlowClient, RAGFlowError


def error_response(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


def _answer_with_default_fields(answer):
    data = dict(answer or {})
    data["answer"] = str(data.get("answer") or data.get("fromKnowledgeBase") or data.get("modelSupplement") or "").strip()
    data.setdefault("fromKnowledgeBase", "")
    data.setdefault("modelSupplement", "")
    data.setdefault("citations", [])
    data.setdefault("relatedGraphNodes", [])
    return data


def _ragflow_answer_payload(ragflow_result):
    retrieved = ragflow_result.get("retrieved") or []
    grounding = " ".join(str(chunk.get("text", "")).strip()[:160] for chunk in retrieved[:2] if str(chunk.get("text", "")).strip())
    return _answer_with_default_fields(
        {
            "answer": ragflow_result.get("answer", ""),
            "fromKnowledgeBase": grounding,
            "modelSupplement": "",
            "citations": ragflow_result.get("citations") or [],
            "relatedGraphNodes": [],
            "engine": "ragflow_primary",
        }
    )


def _citations_from_retrieved(retrieved):
    return [
        {
            "source": chunk.get("source"),
            "page": chunk.get("page", 1),
            "chunkIndex": chunk.get("chunkIndex", 1),
            "score": chunk.get("score", 0),
            "quote": chunk.get("text", "")[:140],
            "concepts": chunk.get("concepts", []),
        }
        for chunk in (retrieved or [])[:3]
    ]


def _normalize_concept_list(values, fallback=None):
    concepts = []
    for item in values or []:
        value = str(item).strip()
        if value and value not in concepts:
            concepts.append(value)
    if concepts:
        return concepts
    fallback_values = []
    for item in fallback or []:
        value = str(item).strip()
        if value and value not in fallback_values:
            fallback_values.append(value)
    return fallback_values


def _extract_concepts_from_text(text, limit=6):
    return _normalize_concept_list(tokenize(text or ""), fallback=None)[:limit]


def _normalize_retrieved_chunks(retrieved):
    normalized = []
    for chunk in retrieved or []:
        item = dict(chunk or {})
        fallback_terms = item.get("matchedTerms") or []
        item["concepts"] = _normalize_concept_list(item.get("concepts") or [], fallback=fallback_terms)
        if not item["concepts"]:
            item["concepts"] = _extract_concepts_from_text(item.get("text", ""))
        item["matchedTerms"] = _normalize_concept_list(item.get("matchedTerms") or [], fallback=item.get("concepts") or [])
        normalized.append(item)
    return normalized


def _hydrate_citations(citations, retrieved):
    retrieved = _normalize_retrieved_chunks(retrieved)
    indexed = {}
    for chunk in retrieved:
        key = (chunk.get("source"), chunk.get("page", 1), chunk.get("chunkIndex", 1))
        indexed[key] = chunk

    hydrated = []
    for citation in citations or []:
        item = dict(citation or {})
        key = (item.get("source"), item.get("page", 1), item.get("chunkIndex", 1))
        matched_chunk = indexed.get(key)
        fallback_terms = (matched_chunk or {}).get("concepts") or (matched_chunk or {}).get("matchedTerms") or []
        item["concepts"] = _normalize_concept_list(item.get("concepts") or [], fallback=fallback_terms)
        if matched_chunk and not item.get("quote"):
            item["quote"] = str(matched_chunk.get("text", ""))[:140]
        hydrated.append(item)
    return hydrated


def _attach_answer_metadata(answer, retrieved, question):
    answer = _answer_with_default_fields(answer)
    retrieved = _normalize_retrieved_chunks(retrieved)
    if not answer.get("citations"):
        answer["citations"] = _citations_from_retrieved(retrieved)
    else:
        answer["citations"] = _hydrate_citations(answer.get("citations"), retrieved)
    answer["retrieved"] = retrieved
    answer["answerMd"] = build_answer_markdown(answer)
    path = highlight_path(STATE["graph"], {"answer": answer.get("answer", ""), "retrieved": retrieved}, question)
    node_by_id = {node.get("id"): node.get("name") for node in STATE.get("graph", {}).get("nodes", [])}
    answer["relatedGraphNodes"] = [node_by_id.get(node_id, node_id) for node_id in path.get("nodeIds", [])[:6]]
    exercises = generate_exercises(STATE["graph"], path, 3)
    return answer, path, exercises


def _retrieval_metadata(engine, mode, retrieved, ready_state="ready", fallback_reason=None):
    return {
        "engine": engine,
        "mode": mode,
        "retrievedCount": len(retrieved or []),
        "fallbackReason": fallback_reason,
        "readyState": ready_state,
    }


def _retrieved_context_window(retrieved, limit=4):
    return list(retrieved or [])[:limit]


def _retrieve_ragflow_chunks_fast(ragflow_client, question, active_document_ids):
    fast = ragflow_client.retrieve_chunks(
        question,
        document_ids=active_document_ids,
        page_size=4,
        top_k=64,
        similarity_threshold=0.22,
    )
    if fast:
        return fast, "fast_path_single_pass"
    broad = ragflow_client.retrieve_chunks(
        question,
        document_ids=active_document_ids,
        page_size=8,
        top_k=256,
        similarity_threshold=0.18,
    )
    return broad, "fast_path_broad_retry"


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
    previous_document_ids = (STATE.get("ragflow") or {}).get("documentIds") or []
    ragflow = {"enabled": False, "ready": True, "status": "disabled", "documentIds": [], "error": None}
    if client:
        try:
            ragflow = {"enabled": True, **client.ingest_documents(documents, replace_document_ids=previous_document_ids)}
        except RAGFlowError as error:
            return error_response(str(error), status=502)
    update_state({"ragflow": ragflow})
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

    ragflow_state = STATE.get("ragflow") or {}
    ragflow_client = get_ragflow_client()
    if not ragflow_state.get("enabled") and isinstance(ragflow_client, RAGFlowClient):
        ragflow_client = None
    llm_client = get_llm_client()

    if ragflow_client:
        active_document_ids = ragflow_state.get("documentIds") or []
        ready = ragflow_state.get("ready", True)
        ready_state = ragflow_state.get("status") or ("ready" if ready else "processing")
        if active_document_ids and not ready:
            retrieval = _retrieval_metadata(
                engine="ragflow",
                mode="indexing_pending",
                retrieved=[],
                ready_state=ready_state,
                fallback_reason=ragflow_state.get("error"),
            )
            return JsonResponse(
                {"ok": False, "error": "RAGFlow is still indexing the latest upload. Please retry in a moment.", "retrieval": retrieval},
                status=409,
            )
        try:
            ragflow_retrieved, retrieval_profile = _retrieve_ragflow_chunks_fast(ragflow_client, question, active_document_ids)
            if not llm_client:
                ragflow_result = ragflow_client.ask(question)
                if not ragflow_result.get("retrieved"):
                    ragflow_result["retrieved"] = ragflow_retrieved
                if not ragflow_result.get("citations"):
                    ragflow_result["citations"] = _citations_from_retrieved(ragflow_retrieved)
                answer = _ragflow_answer_payload(ragflow_result)
                answer, path, exercises = _attach_answer_metadata(answer, ragflow_result.get("retrieved") or [], question)
                retrieval_mode = "ragflow_chat_completion"
                if ragflow_retrieved:
                    retrieval_mode = "ragflow_retrieval_chat_answer"
                retrieval = _retrieval_metadata("ragflow", retrieval_mode, ragflow_retrieved, ready_state=ready_state)
                retrieval["profile"] = retrieval_profile
                return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises, "retrieval": retrieval})

            if ragflow_retrieved:
                try:
                    retrieved_context = _retrieved_context_window(ragflow_retrieved, limit=4)
                    if hasattr(llm_client, "generate_grounded_answer"):
                        answer = llm_client.generate_grounded_answer(question, retrieved_context, graph_context_for_answer(question, retrieved_context))
                    else:
                        answer = {
                            "answer": llm_client.generate_answer(question, retrieved_context),
                            "fromKnowledgeBase": "",
                            "modelSupplement": "",
                            "citations": [],
                            "relatedGraphNodes": [],
                            "engine": "llm_with_kb",
                        }
                except RAGFlowError as error:
                    return JsonResponse({"ok": False, "error": str(error)}, status=502)
                answer["engine"] = "llm_with_kb"
                answer, path, exercises = _attach_answer_metadata(answer, ragflow_retrieved, question)
                retrieval = _retrieval_metadata("ragflow", "ragflow_retrieval_llm", ragflow_retrieved, ready_state=ready_state)
                retrieval["profile"] = retrieval_profile
                return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises, "retrieval": retrieval})

            if llm_client:
                miss_answer = {
                    "answer": "RAGFlow did not retrieve any matching knowledge-base chunks for this question.",
                    "fromKnowledgeBase": "",
                    "modelSupplement": "",
                    "citations": [],
                    "relatedGraphNodes": [],
                    "engine": "llm_with_kb",
                }
                miss_answer, path, exercises = _attach_answer_metadata(miss_answer, [], question)
                retrieval = _retrieval_metadata("ragflow", "ragflow_retrieval_llm", [], ready_state=ready_state)
                retrieval["profile"] = retrieval_profile
                return JsonResponse({"answer": miss_answer, "graphPath": path, "exercises": exercises, "retrieval": retrieval})
        except RAGFlowError as error:
            if not llm_client:
                return JsonResponse({"ok": False, "error": str(error)}, status=502)

            retrieved = retrieve_chunks(STATE["kb"], question, top_k=6)
            if not retrieved:
                retrieved = [serialize_chunk(chunk) for chunk in STATE.get("kb", {}).get("chunks", [])[:3]]
            try:
                retrieved_context = _retrieved_context_window(retrieved, limit=4)
                if hasattr(llm_client, "generate_grounded_answer"):
                    answer = llm_client.generate_grounded_answer(question, retrieved_context, graph_context_for_answer(question, retrieved_context))
                else:
                    answer = {
                        "answer": llm_client.generate_answer(question, retrieved_context),
                        "fromKnowledgeBase": "",
                        "modelSupplement": "",
                        "citations": [],
                        "relatedGraphNodes": [],
                        "engine": "local_llm_fallback",
                    }
            except RAGFlowError as llm_error:
                return JsonResponse({"ok": False, "error": str(llm_error)}, status=502)
            answer["engine"] = "local_llm_fallback"
            answer, path, exercises = _attach_answer_metadata(answer, retrieved, question)
            retrieval = _retrieval_metadata("local", "fallback_keyword_retrieval", retrieved, fallback_reason=str(error))
            return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises, "retrieval": retrieval})

    if not llm_client:
        return error_response("RAGFlow or LLM is required for KnowBook API answers.", status=503)

    retrieved = retrieve_chunks(STATE["kb"], question, top_k=6)
    if not retrieved:
        retrieved = [serialize_chunk(chunk) for chunk in STATE.get("kb", {}).get("chunks", [])[:3]]
    try:
        retrieved_context = _retrieved_context_window(retrieved, limit=4)
        if hasattr(llm_client, "generate_grounded_answer"):
            answer = llm_client.generate_grounded_answer(question, retrieved_context, graph_context_for_answer(question, retrieved_context))
        else:
            answer = {
                "answer": llm_client.generate_answer(question, retrieved_context),
                "fromKnowledgeBase": "",
                "modelSupplement": "",
                "citations": [],
                "relatedGraphNodes": [],
                "engine": "local_llm_fallback",
            }
    except RAGFlowError as error:
        return error_response(str(error), status=502)
    answer["engine"] = "local_llm_fallback"
    answer, path, exercises = _attach_answer_metadata(answer, retrieved, question)
    retrieval = _retrieval_metadata("local", "local_keyword_retrieval", retrieved)
    return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises, "retrieval": retrieval})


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
    fallback_explanation = fallback_node_explanation(node, chunks)
    explanation = {**fallback_explanation, **(explanation or {}), "nodeId": node_id}
    for key in ["learningPath", "prerequisiteNodes", "directPrerequisiteNodes"]:
        if not explanation.get(key):
            explanation[key] = fallback_explanation.get(key, [])
    if not explanation.get("recommendedNextNode"):
        explanation["recommendedNextNode"] = fallback_explanation.get("recommendedNextNode")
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
