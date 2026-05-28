import os


class RAGFlowError(RuntimeError):
    pass


def _default_session():
    try:
        import requests
    except ImportError as exc:
        raise RAGFlowError("requests is required for real RAGFlow integration") from exc
    return requests.Session()


class RAGFlowClient:
    def __init__(self, base_url, api_key, dataset_id, chat_id, model=None, session=None, timeout=60):
        self.base_url = str(base_url).rstrip("/")
        self.api_key = api_key
        self.dataset_id = dataset_id
        self.chat_id = chat_id
        self.model = model or self._derive_model_from_chat_id(chat_id)
        self.session = session
        self.timeout = timeout

    @classmethod
    def from_env(cls, environ=None, session=None):
        env = environ if environ is not None else os.environ
        required = {
            "base_url": env.get("RAGFLOW_BASE_URL"),
            "api_key": env.get("RAGFLOW_API_KEY"),
            "dataset_id": env.get("RAGFLOW_DATASET_ID"),
            "chat_id": env.get("RAGFLOW_CHAT_ID"),
        }
        if not all(required.values()):
            return None
        return cls(session=session, model=env.get("RAGFLOW_MODEL"), **required)

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.api_key}"}

    def _derive_model_from_chat_id(self, chat_id):
        value = str(chat_id or "")
        return value.split("___", 1)[0] if "___" in value else value

    def _post(self, path, **kwargs):
        session = self.session or _default_session()
        try:
            response = session.post(
                f"{self.base_url}{path}",
                headers={**self.headers, **kwargs.pop("headers", {})},
                timeout=self.timeout,
                **kwargs,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise RAGFlowError(f"RAGFlow request failed: {exc}") from exc
        code = payload.get("code")
        if code not in (None, 0, "0"):
            raise RAGFlowError(payload.get("message") or payload.get("msg") or str(payload))
        return payload

    def ingest_documents(self, documents):
        files = []
        for index, document in enumerate(documents or []):
            text = str(document.get("text") or "")
            if not text.strip():
                continue
            filename = document.get("name") or f"knowbook-{index + 1}.md"
            files.append(("file", (filename, text.encode("utf-8"), "text/markdown")))

        if not files:
            return {"documentIds": [], "documents": []}

        upload = self._post(f"/api/v1/datasets/{self.dataset_id}/documents", files=files)
        uploaded = upload.get("data") or upload.get("documents") or []
        if isinstance(uploaded, dict):
            uploaded = uploaded.get("documents") or uploaded.get("data") or [uploaded]

        document_ids = [item.get("id") for item in uploaded if isinstance(item, dict) and item.get("id")]
        if document_ids:
            self._post(
                f"/api/v1/datasets/{self.dataset_id}/chunks",
                json={"document_ids": document_ids},
                headers={"Content-Type": "application/json"},
            )

        return {"documentIds": document_ids, "documents": uploaded}

    def ask(self, question):
        payload = self._post(
            f"/api/v1/chats_openai/{self.chat_id}/chat/completions",
            json={
                "model": self.model,
                "stream": False,
                "messages": [{"role": "user", "content": question}],
                "extra_body": {"reference": True},
            },
            headers={"Content-Type": "application/json"},
        )
        data = payload.get("data") or payload
        answer_text = self._extract_answer_text(data)
        references = self._extract_references(data)
        return {
            "answer": answer_text,
            "citations": self._to_citations(references),
            "retrieved": self._to_retrieved(references),
        }

    def _extract_answer_text(self, data):
        if isinstance(data, dict):
            if data.get("answer"):
                return data["answer"]
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                return message.get("content") or choices[0].get("text") or ""
        return str(data or "")

    def _extract_references(self, data):
        if not isinstance(data, dict):
            return []
        reference = data.get("reference") or data.get("references") or {}
        if isinstance(reference, list):
            return reference
        if isinstance(reference, dict):
            return reference.get("chunks") or reference.get("documents") or reference.get("data") or []
        return []

    @staticmethod
    def _extract_page(item):
        page_num = item.get("page_num")
        if isinstance(page_num, list) and page_num:
            return int(page_num[0])
        if isinstance(page_num, (int, float)):
            return int(page_num)
        page = item.get("page") or item.get("page_number")
        if isinstance(page, list) and page:
            return int(page[0])
        if isinstance(page, (int, float)):
            return int(page)
        return 1

    def _to_citations(self, references):
        citations = []
        for index, item in enumerate(references or []):
            if not isinstance(item, dict):
                continue
            citations.append({
                "source": item.get("source") or item.get("docnm_kwd") or item.get("document_name") or f"RAGFlow 文档 {index + 1}",
                "page": self._extract_page(item),
                "chunkIndex": item.get("chunkIndex") or item.get("chunk_id") or index + 1,
                "score": item.get("score") or item.get("similarity") or item.get("vector_similarity") or 0,
                "quote": (item.get("quote") or item.get("content") or item.get("text") or "")[:160],
            })
        return citations

    def _to_retrieved(self, references):
        retrieved = []
        for index, item in enumerate(references or []):
            if not isinstance(item, dict):
                continue
            text = item.get("content") or item.get("text") or item.get("quote") or ""
            retrieved.append({
                "id": item.get("id") or item.get("chunk_id") or f"ragflow-chunk-{index + 1}",
                "source": item.get("source") or item.get("docnm_kwd") or item.get("document_name") or f"RAGFlow 文档 {index + 1}",
                "page": self._extract_page(item),
                "chunkIndex": item.get("chunkIndex") or index + 1,
                "text": text,
                "score": item.get("score") or item.get("similarity") or 0,
                "matchedTerms": [],
            })
        return retrieved
