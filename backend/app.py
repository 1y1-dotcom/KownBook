from flask import Flask, jsonify, request
from flask_cors import CORS

from ragflow_mock import (
    answer_question,
    build_knowledge_base,
    extract_graph,
    generate_exercises,
    grade_exercises,
    highlight_path,
)


app = Flask(__name__)
CORS(app)

STATE = {
    "kb": build_knowledge_base(),
}
STATE["graph"] = extract_graph(STATE["kb"])


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "engine": "KnowBook Flask + RAGFlow-style mock"})


@app.post("/api/ingest")
def ingest():
    payload = request.get_json(silent=True) or {}
    documents = payload.get("documents") or []
    STATE["kb"] = build_knowledge_base(documents)
    STATE["graph"] = extract_graph(STATE["kb"])
    return jsonify({"knowledgeBase": STATE["kb"], "graph": STATE["graph"]})


@app.get("/api/graph")
def graph():
    return jsonify(STATE["graph"])


@app.post("/api/ask")
def ask():
    payload = request.get_json(silent=True) or {}
    question = payload.get("question", "")
    answer = answer_question(STATE["kb"], question)
    path = highlight_path(STATE["graph"], answer, question)
    exercises = generate_exercises(STATE["graph"], path, 3)
    return jsonify({"answer": answer, "graphPath": path, "exercises": exercises})


@app.post("/api/practice/grade")
def grade_practice():
    payload = request.get_json(silent=True) or {}
    exercises = payload.get("exercises") or []
    answers = payload.get("answers") or {}
    return jsonify(grade_exercises(exercises, answers))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
