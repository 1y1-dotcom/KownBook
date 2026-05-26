import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from ragflow_mock import (
    answer_question,
    build_knowledge_base,
    extract_graph,
    generate_exercises,
    grade_exercises,
    highlight_path,
)


STATE = {
    "kb": build_knowledge_base(),
}
STATE["graph"] = extract_graph(STATE["kb"])


def cors_middleware(get_response):
    def middleware(request):
        if request.method == "OPTIONS":
            response = JsonResponse({"ok": True})
        else:
            response = get_response(request)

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


def health(_request):
    return JsonResponse({"ok": True, "engine": "KnowBook Django + RAGFlow-style mock"})


@csrf_exempt
def ingest(request):
    payload = parse_json_body(request)
    documents = payload.get("documents") or []
    STATE["kb"] = build_knowledge_base(documents)
    STATE["graph"] = extract_graph(STATE["kb"])
    return JsonResponse({"knowledgeBase": STATE["kb"], "graph": STATE["graph"]})


def graph(_request):
    return JsonResponse(STATE["graph"])


@csrf_exempt
def ask(request):
    payload = parse_json_body(request)
    question = payload.get("question", "")
    answer = answer_question(STATE["kb"], question)
    path = highlight_path(STATE["graph"], answer, question)
    exercises = generate_exercises(STATE["graph"], path, 3)
    return JsonResponse({"answer": answer, "graphPath": path, "exercises": exercises})


@csrf_exempt
def grade_practice(request):
    payload = parse_json_body(request)
    exercises = payload.get("exercises") or []
    answers = payload.get("answers") or {}
    return JsonResponse(grade_exercises(exercises, answers))
