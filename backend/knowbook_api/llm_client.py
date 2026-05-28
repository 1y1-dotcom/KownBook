import json
import os
import re

from knowbook_api.ragflow_client import RAGFlowError


def _default_session():
    try:
        import requests
    except ImportError as exc:
        raise RAGFlowError("requests is required for LLM integration") from exc
    return requests.Session()


class LLMClient:
    def __init__(self, base_url, api_key, model, session=None, timeout=60):
        self.base_url = str(base_url).rstrip("/")
        self.api_key = api_key
        self.model = model
        self.session = session
        self.timeout = timeout

    @classmethod
    def from_env(cls, environ=None, session=None):
        env = environ if environ is not None else os.environ
        base_url = env.get("LLM_BASE_URL") or env.get("OPENAI_BASE_URL")
        api_key = env.get("LLM_API_KEY") or env.get("OPENAI_API_KEY")
        model = env.get("LLM_MODEL") or env.get("OPENAI_MODEL")
        if not (base_url and api_key and model):
            return None
        return cls(base_url, api_key, model, session=session)

    @staticmethod
    def parse_json_content(content, fallback=None):
        text = str(content or "").strip()
        fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
        else:
            first_object = text.find("{")
            first_array = text.find("[")
            starts = [index for index in (first_object, first_array) if index >= 0]
            if starts:
                start = min(starts)
                end = max(text.rfind("}"), text.rfind("]"))
                if end >= start:
                    text = text[start:end + 1]
        try:
            return json.loads(text)
        except (TypeError, ValueError):
            return fallback

    def generate_answer(self, question, retrieved_chunks):
        context = self._format_context(retrieved_chunks)
        return self._chat_completion(
            [
                {
                    "role": "system",
                    "content": (
                        "You are KnowBook's course tutor. Answer clearly using the provided course "
                        "material as evidence, and include helpful explanation when useful."
                    ),
                },
                {"role": "user", "content": f"Question: {question}\n\nCourse chunks:\n{context}"},
            ],
            temperature=0.2,
        ).strip()

    def generate_json(self, system_prompt, user_payload, fallback):
        content = self._chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, default=str)},
            ],
            temperature=0.15,
        )
        return self.parse_json_content(content, fallback=fallback)

    def generate_semantic_knowledge_base(self, documents, chunk_options=None):
        fallback = {"chunks": []}
        return self.generate_json(
            (
                "You are KnowBook's semantic chunking engine. Read uploaded learning material and split it by "
                "meaning, concept boundaries, derivation chains, examples, counterexamples, and applications. "
                "Choose chunk boundaries yourself; do not depend on user-selected chunk size or overlap. "
                "Each chunk should be focused enough to summarize into clear tags, but complete enough to support "
                "retrieval, citation, and practice questions. Return strict JSON only. "
                "The JSON must contain chunks. Each chunk must include id,title,concepts,text,purpose,"
                "prerequisites,difficulty,sourceSpans. Use difficulty values foundation, core, extension, "
                "variant, application, or pitfall."
            ),
            {"documents": documents or [], "chunkingPolicy": {"mode": "auto_semantic_tag_suitable"}, "chunkOptions": chunk_options or {}},
            fallback,
        )

    def generate_knowledge_enrichment(self, kb, graph_mode=None, graph_template=None):
        fallback = {"summary": {}, "keywordIndex": [], "qaPairs": [], "graph": None}
        mode = graph_mode or "algorithm_problem_solution"
        template = graph_template or {}
        return self.generate_json(
            (
                "You are KnowBook's template-driven knowledge graph engine. Use both the knowledge base chunks "
                "and your own subject knowledge to build a graph that strictly follows the requested graph mode. "
                "Return strict JSON only with summary, keywordIndex, qaPairs, graph. graph.nodes must include "
                "id,name,type,level,summary,keywords,sourceChunkIds,importance,learningGoal,suggestedQuestions,metadata. "
                "graph.links must include source,target,type,label,weight,reason,metadata. "
                "Only use node types and relation types from the provided graphTemplate. "
                "For algorithm_problem_solution, organize the graph as scenario -> thinking_model -> solution "
                "-> implementation -> complexity_boundary. For systems_layered, keep hardware, kernel/runtime, "
                "and application/language abstraction explicitly connected. For fullstack_component_dependency, "
                "focus on components, data access, APIs, storage, and styling dependencies."
            ),
            {"graphMode": mode, "graphTemplate": template, "chunks": self._compact_chunks(kb), "stats": kb.get("stats", {})},
            fallback,
        )

    def summarize_graph_context_batches(self, kb, graph_mode=None, graph_template=None, batch_size=6):
        mode = graph_mode or "algorithm_problem_solution"
        template = graph_template or {}
        batches = self._compact_chunk_batches(kb, batch_size=batch_size)
        route_notes = []
        for index, batch in enumerate(batches, 1):
            batch_focus = f"batch-{index}"
            if batch:
                batch_focus = batch[0].get("title") or batch[0].get("id") or batch_focus
            note = self.generate_json(
                (
                    "You are KnowBook's learning-route batch summarizer. Read every chunk batch and distill only the "
                    "information needed to build a study progression. Return strict JSON only with batch,batchFocus,"
                    "mustLearnFirst,importantTransitions,branchCandidates,coverageNotes. Respect the provided graph mode "
                    "and graph template. Highlight starting points, what should be learned next, and which alternatives "
                    "need tradeoff comparison."
                ),
                {
                    "graphMode": mode,
                    "graphTemplate": template,
                    "batchNumber": index,
                    "batchCount": len(batches),
                    "chunks": batch,
                    "stats": kb.get("stats", {}),
                },
                {
                    "batch": index,
                    "batchFocus": batch_focus,
                    "mustLearnFirst": [],
                    "importantTransitions": [],
                    "branchCandidates": [],
                    "coverageNotes": [],
                },
            )
            route_notes.append(note)
        total_chunks = len(kb.get("chunks", []))
        return {
            "routeNotes": route_notes,
            "contextCoverage": {
                "chunksRead": total_chunks,
                "totalChunks": total_chunks,
                "coverageRatio": 1.0 if total_chunks else 1.0,
            },
            "contextBatches": len(batches) or 1,
            "contextStrategy": "full_batch_route_summarization",
        }

    def generate_knowledge_enrichment_from_route_summary(self, kb, route_summary, graph_mode=None, graph_template=None):
        fallback = {"summary": {}, "keywordIndex": [], "qaPairs": [], "graph": None}
        mode = graph_mode or "algorithm_problem_solution"
        template = graph_template or {}
        return self.generate_json(
            (
                "You are KnowBook's final graph compiler. Build the final graph and learningRoute from the provided "
                "full-batch route summary. Return strict JSON only with summary, keywordIndex, qaPairs, graph. "
                "graph must include nodes, links, learningRoute, startNodes, branchGroups, progressionSummary. "
                "Each learningRoute step must include id,title,nodeId,stage,whyLearnNow,learnAfter,extendsTo,"
                "branchOptions,recommendedQuestions. Only use node and relation types from graphTemplate."
            ),
            {
                "graphMode": mode,
                "graphTemplate": template,
                "routeSummary": route_summary,
                "stats": kb.get("stats", {}),
            },
            fallback,
        )

    def explain_graph_node(self, node, neighbors, chunks, path_context=None):
        fallback = {
            "nodeId": node.get("id", ""),
            "title": node.get("name", "Knowledge node"),
            "explanation": "The model did not return a parseable explanation.",
            "knowledgeBaseGrounding": "",
            "modelExpansion": "",
            "learningPath": [],
            "prerequisiteNodes": [],
            "directPrerequisiteNodes": [],
            "recommendedNextNode": None,
            "examples": [],
            "pitfalls": [],
            "relatedConcepts": [],
            "commonMistakes": [],
            "suggestedQuestions": [],
            "citations": [],
        }
        return self.generate_json(
            (
                "You are KnowBook's graph node explainer. Return strict JSON only. Explain the node using both "
                "knowledge base evidence and your own subject knowledge. Clearly separate uploaded material "
                "evidence from model expansion. Required fields: nodeId,title,explanation,"
                "knowledgeBaseGrounding,modelExpansion,learningPath,prerequisiteNodes,"
                "directPrerequisiteNodes,recommendedNextNode,examples,pitfalls,relatedConcepts,"
                "commonMistakes,suggestedQuestions,citations. Use pathContext.roadmap to list all prerequisite "
                "nodes and one recommended next node; do not invent more than one next node."
            ),
            {"node": node, "neighbors": neighbors, "chunks": chunks[:6], "pathContext": path_context or {}},
            fallback,
        )

    def generate_grounded_answer(self, question, retrieved_chunks, graph_context=None):
        fallback = {
            "answer": "",
            "fromKnowledgeBase": "",
            "modelSupplement": "",
            "citations": [],
            "relatedGraphNodes": [],
            "engine": "llm_with_kb",
        }
        payload = self.generate_json(
            (
                "You are KnowBook's answer engine. Answer by combining retrieved knowledge-base chunks and your "
                "own general subject knowledge. Do not only quote the knowledge base. Clearly separate uploaded "
                "material evidence from model supplement. Return strict JSON only with answer,fromKnowledgeBase,"
                "modelSupplement,citations,relatedGraphNodes,engine. Set engine to llm_with_kb."
            ),
            {
                "question": question,
                "retrievedChunks": self._compact_retrieved(retrieved_chunks),
                "graphContext": graph_context or {},
            },
            fallback,
        ) or fallback
        payload["engine"] = "llm_with_kb"
        return payload

    def generate_practice_questions(self, kb, graph, count=5):
        fallback = {"questions": []}
        return self.generate_json(
            (
                "You are KnowBook's practice question writer. Return strict JSON only. Return a questions array. "
                "Each question must include id,nodeId,nodeName,question,options,answerIndex,explanation,"
                "expectedKeywords and must be grounded in the chunks."
            ),
            {"count": count, "chunks": self._compact_chunks(kb), "graph": graph},
            fallback,
        )

    def _chat_completion(self, messages, temperature=0.2):
        session = self.session or _default_session()
        try:
            response = session.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={"model": self.model, "temperature": temperature, "messages": messages},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise RAGFlowError(f"LLM request failed: {exc}") from exc

        choices = payload.get("choices") or []
        if not choices:
            raise RAGFlowError("LLM response did not include choices")
        message = choices[0].get("message") or {}
        return (message.get("content") or choices[0].get("text") or "").strip()

    def _format_context(self, retrieved_chunks):
        rows = []
        for index, chunk in enumerate((retrieved_chunks or [])[:5], 1):
            rows.append(
                f"[{index}] source: {chunk.get('source', 'unknown')} "
                f"page {chunk.get('page', 1)} chunk {chunk.get('chunkIndex', index)}\n"
                f"{chunk.get('text', '')}"
            )
        return "\n\n".join(rows) or "No available material chunks."

    def _compact_chunks(self, kb, limit=12):
        chunks = []
        for chunk in (kb.get("chunks") or [])[:limit]:
            chunks.append({
                "id": chunk.get("id"),
                "title": chunk.get("title"),
                "source": chunk.get("source"),
                "chunkIndex": chunk.get("chunkIndex"),
                "text": chunk.get("text", "")[:1200],
                "concepts": chunk.get("concepts", []),
                "purpose": chunk.get("purpose", ""),
                "difficulty": chunk.get("difficulty", ""),
            })
        return chunks

    def _compact_chunk_batches(self, kb, batch_size=6):
        rows = self._compact_chunks(kb, limit=len(kb.get("chunks") or []))
        if not rows:
            return [[]]
        return [rows[index:index + batch_size] for index in range(0, len(rows), batch_size)]

    def _compact_retrieved(self, retrieved_chunks, limit=8):
        rows = []
        for chunk in (retrieved_chunks or [])[:limit]:
            rows.append({
                "id": chunk.get("id"),
                "title": chunk.get("title"),
                "source": chunk.get("source"),
                "chunkIndex": chunk.get("chunkIndex"),
                "score": chunk.get("score"),
                "text": chunk.get("text", "")[:1200],
                "concepts": chunk.get("concepts", []),
            })
        return rows
