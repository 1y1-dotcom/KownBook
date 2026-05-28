import json
import re

from ragflow_mock import GRAPH_MODE_ALIASES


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
