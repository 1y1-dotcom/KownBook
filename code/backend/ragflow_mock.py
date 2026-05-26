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


STOP_WORDS = {"的", "了", "和", "是", "在", "可以", "应该", "什么", "为什么", "怎么", "如何"}


def normalize_text(text):
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n")).strip()


def tokenize(text):
    text = normalize_text(text).lower()
    latin = re.findall(r"[a-z0-9]+", text)
    chinese_phrases = re.findall(r"[\u4e00-\u9fa5]{2,}", text)
    chinese_pairs = []
    for phrase in chinese_phrases:
        chinese_pairs.extend(phrase[index:index + 2] for index in range(max(0, len(phrase) - 1)))
    return [term for term in [*latin, *chinese_phrases, *chinese_pairs] if len(term) > 1 and term not in STOP_WORDS]


def chunk_text(text, chunk_size=420):
    sentences = [item.strip() for item in re.split(r"(?<=[。！？!?；;.\n])", normalize_text(text)) if item.strip()]
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current + sentence) > chunk_size and current:
            chunks.append(current.strip())
            current = ""
        current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks or [normalize_text(text)]


def build_knowledge_base(documents=None):
    docs = documents or [{"name": "CoursePilot AI 示例资料.md", "text": DEFAULT_TEXT}]
    normalized_docs = [
        {"id": f"doc-{index + 1}", "name": doc.get("name") or f"资料 {index + 1}", "text": normalize_text(doc.get("text", ""))}
        for index, doc in enumerate(docs)
        if normalize_text(doc.get("text", ""))
    ]
    chunks = []
    for doc in normalized_docs:
        for index, text in enumerate(chunk_text(doc["text"])):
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
        "stats": {
            "documents": len(normalized_docs),
            "chunks": len(chunks),
            "characters": sum(len(doc["text"]) for doc in normalized_docs),
            "totalTerms": sum(len(chunk["tokens"]) for chunk in chunks),
        },
    }


def retrieve_chunks(kb, question, top_k=4):
    query_terms = tokenize(question)
    scored = []
    for chunk in kb["chunks"]:
        matched = [term for term in query_terms if chunk["termFrequency"].get(term, 0) > 0]
        score = 0
        for term in matched:
            score += 1 + math.log(1 + chunk["termFrequency"][term])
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


def infer_category(term):
    lower = term.lower()
    if re.search(r"rag|检索|引用|知识|资料|chunk|embedding|向量|ragflow", lower):
        return "RAG 流程"
    if re.search(r"tcp|udp|握手|连接|流量|拥塞|可靠", lower):
        return "课程概念"
    if re.search(r"题|练习|复习|学习|计划|错题|薄弱|deeptutor", lower):
        return "学习行为"
    return "核心概念"


def extract_graph(kb):
    all_terms = Counter(term for chunk in kb["chunks"] for term in chunk["tokens"])
    terms = [term for term, _ in all_terms.most_common(18)]
    nodes = []
    for term in terms:
        node_id = "node-" + re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "-", term.lower()).strip("-")
        hits = [chunk for chunk in kb["chunks"] if term in chunk["tokens"]]
        nodes.append({
            "id": node_id,
            "name": term,
            "category": infer_category(term),
            "symbolSize": min(62, 28 + len(hits) * 8),
            "value": max(1, len(hits)),
            "mastery": 0.82,
            "weak": False,
        })
    links = []
    for index in range(max(0, len(nodes) - 1)):
        links.append({
            "id": f"edge-{index + 1}",
            "source": nodes[index]["id"],
            "target": nodes[index + 1]["id"],
            "value": "相关",
        })
    return {
        "engine": "RAGFlow-style Django GraphRAG JSON",
        "categories": [{"name": name} for name in ["核心概念", "RAG 流程", "课程概念", "学习行为"]],
        "nodes": nodes,
        "links": links,
    }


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

