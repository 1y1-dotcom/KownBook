import os
import re
import time


class RAGFlowError(RuntimeError):
    pass


STOP_WORDS = {
    "的", "了", "和", "是", "在", "可以", "应该", "什么", "为什么", "怎么", "如何",
    "请问", "请", "一下", "一下子", "是否", "吗", "呢", "呀", "啊",
}
DEFAULT_MARKDOWN_CHUNK_METHOD = "book"
DEFAULT_MARKDOWN_PARSER_CONFIG = {
    "chunk_token_num": 256,
    "delimiter": "\n\n",
    "html4excel": False,
    "graphrag": {"use_graphrag": False},
    "raptor": {"use_raptor": False},
}


def _default_session():
    try:
        import requests
    except ImportError as exc:
        raise RAGFlowError("requests is required for real RAGFlow integration") from exc
    return requests.Session()


def _normalize_text(text):
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n")).strip()


def _tokenize_keywords(text):
    text = _normalize_text(text).lower()
    latin = re.findall(r"[a-z0-9][a-z0-9_./+\-]*", text)
    chinese_phrases = re.findall(r"[\u4e00-\u9fa5]{2,}", text)
    grams = []
    for phrase in chinese_phrases:
        max_size = min(4, len(phrase))
        for size in range(2, max_size + 1):
            grams.extend(phrase[index:index + size] for index in range(0, len(phrase) - size + 1))
        grams.append(phrase)
    terms = []
    for term in [*latin, *chinese_phrases, *grams]:
        cleaned = term.strip()
        if len(cleaned) <= 1 or cleaned in STOP_WORDS:
            continue
        if cleaned.startswith(("为什么", "怎么", "如何", "请问")) and len(cleaned) > 2:
            cleaned = cleaned[2:]
        if cleaned and cleaned not in STOP_WORDS:
            terms.append(cleaned)
    return list(dict.fromkeys(terms))


def _matched_terms(question, text, limit=8):
    query_terms = _tokenize_keywords(question)
    if not query_terms:
        return []
    haystack = _normalize_text(text).lower()
    matched = [term for term in query_terms if term and term in haystack]
    return matched[:limit]


def _listify_terms(value):
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        parts = re.split(r"[,，、;\n]+", value)
        return [item.strip() for item in parts if item.strip()]
    return []


def _concept_tags(item, question, text, limit=6):
    concepts = []
    for candidate in (
        item.get("concepts"),
        item.get("important_keywords"),
        item.get("keywords"),
    ):
        concepts.extend(_listify_terms(candidate))
    if not concepts:
        concepts.extend(_matched_terms(question, text, limit=limit))
    if not concepts:
        concepts.extend(_tokenize_keywords(text)[:limit])
    deduped = []
    for concept in concepts:
        if concept and concept not in deduped:
            deduped.append(concept)
    return deduped[:limit]


def _is_markdown_filename(filename):
    name = str(filename or "").strip().lower()
    return name.endswith((".md", ".markdown", ".mdx"))


def _txt_upload_name(filename, fallback_stem):
    original = str(filename or "").strip()
    if not original:
        return f"{fallback_stem}.txt"
    stem, _ext = os.path.splitext(original)
    stem = stem or fallback_stem
    return f"{stem}.txt"


class RAGFlowClient:
    def __init__(
        self,
        base_url,
        api_key,
        dataset_id,
        chat_id,
        model=None,
        session=None,
        timeout=60,
        ready_timeout=30,
        poll_interval=2,
    ):
        self.base_url = str(base_url).rstrip("/")
        self.api_key = api_key
        self.dataset_id = dataset_id
        self.chat_id = chat_id
        self.model = model or self._derive_model_from_chat_id(chat_id)
        self.session = session
        self.timeout = timeout
        self.ready_timeout = ready_timeout
        self.poll_interval = poll_interval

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
        return cls(
            session=session,
            model=env.get("RAGFLOW_MODEL"),
            ready_timeout=float(env.get("RAGFLOW_READY_TIMEOUT", 30)),
            poll_interval=float(env.get("RAGFLOW_POLL_INTERVAL", 2)),
            **required,
        )

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.api_key}"}

    def _derive_model_from_chat_id(self, chat_id):
        value = str(chat_id or "")
        return value.split("___", 1)[0] if "___" in value else value

    def _session_request(self, session, method, url, **kwargs):
        if hasattr(session, "request"):
            return session.request(method, url, **kwargs)
        method_name = str(method or "").lower()
        handler = getattr(session, method_name, None)
        if not handler:
            raise AttributeError(f"session does not support {method_name}")
        return handler(url, **kwargs)

    def _request(self, method, path, **kwargs):
        session = self.session or _default_session()
        try:
            response = self._session_request(
                session,
                method,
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

    def _get(self, path, **kwargs):
        return self._request("GET", path, **kwargs)

    def _post(self, path, **kwargs):
        return self._request("POST", path, **kwargs)

    def _put(self, path, **kwargs):
        return self._request("PUT", path, **kwargs)

    def _delete(self, path, **kwargs):
        return self._request("DELETE", path, **kwargs)

    def _payload_data(self, payload):
        if not isinstance(payload, dict):
            return payload
        return payload.get("data", payload)

    def _as_list(self, value):
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            for key in ("docs", "documents", "items", "data", "rows", "chunks"):
                nested = value.get(key)
                if isinstance(nested, list):
                    return nested
        return []

    def _normalize_document_ids(self, document_ids):
        return [str(item) for item in (document_ids or []) if str(item).strip()]

    def _normalize_document_name(self, name):
        return str(name or "").strip().lower()

    def _document_name(self, document):
        if not isinstance(document, dict):
            return ""
        return (
            document.get("name")
            or document.get("document_name")
            or document.get("docnm_kwd")
            or document.get("document_keyword")
            or ""
        )

    def _empty_delete_result(self):
        return {"deletedDocumentIds": [], "deletedCount": 0, "skippedDocumentIds": [], "warning": None}

    def _merge_delete_results(self, *results):
        merged = self._empty_delete_result()
        warnings = []
        for result in results:
            if not result:
                continue
            merged["deletedDocumentIds"].extend(result.get("deletedDocumentIds") or [])
            merged["skippedDocumentIds"].extend(result.get("skippedDocumentIds") or [])
            if result.get("warning"):
                warnings.append(str(result["warning"]))
        merged["deletedDocumentIds"] = list(dict.fromkeys(merged["deletedDocumentIds"]))
        merged["skippedDocumentIds"] = list(dict.fromkeys(merged["skippedDocumentIds"]))
        merged["deletedCount"] = len(merged["deletedDocumentIds"])
        merged["warning"] = " | ".join(warnings) if warnings else None
        return merged

    def _is_stale_document_delete_error(self, error):
        message = str(error or "").lower()
        stale_markers = [
            "document not found",
            "documents do not belong to dataset",
            "do not belong to dataset",
            "does not belong to dataset",
            "not belong to dataset",
        ]
        return any(marker in message for marker in stale_markers)

    def _is_duplicate_document_name_error(self, error):
        message = str(error or "").lower()
        return "duplicated document name" in message or "duplicate document name" in message

    def _document_state(self, document):
        value = str(document.get("run") or document.get("status") or "").strip().lower()
        if value in {"done", "finish", "finished", "completed", "complete", "ready", "success", "succeeded", "parsed", "1"}:
            return "ready"
        if value in {"failed", "failure", "error", "cancel", "cancelled", "canceled"}:
            return "failed"
        if value in {"", "0", "pending", "queued", "waiting", "start", "running", "processing", "parsing", "2", "3", "4"}:
            return "processing"
        return "processing"

    def delete_documents(self, document_ids):
        document_ids = self._normalize_document_ids(document_ids)
        if not document_ids:
            return self._empty_delete_result()
        try:
            self._delete(
                f"/api/v1/datasets/{self.dataset_id}/documents",
                json={"ids": document_ids},
                headers={"Content-Type": "application/json"},
            )
            return {"deletedDocumentIds": document_ids, "deletedCount": len(document_ids), "skippedDocumentIds": [], "warning": None}
        except RAGFlowError as error:
            if self._is_stale_document_delete_error(error):
                return {
                    "deletedDocumentIds": [],
                    "deletedCount": 0,
                    "skippedDocumentIds": document_ids,
                    "warning": f"Skipped stale RAGFlow document cleanup: {error}",
                }
            raise

    def list_documents(self, page=1, page_size=100):
        payload = self._get(
            f"/api/v1/datasets/{self.dataset_id}/documents",
            params={"page": page, "page_size": page_size},
        )
        return self._as_list(self._payload_data(payload))

    def delete_documents_by_names(self, document_names):
        target_names = {
            self._normalize_document_name(name)
            for name in (document_names or [])
            if self._normalize_document_name(name)
        }
        if not target_names:
            return self._empty_delete_result()
        try:
            documents = self.list_documents(page=1, page_size=1000)
        except RAGFlowError as error:
            result = self._empty_delete_result()
            result["warning"] = f"Skipped same-name RAGFlow cleanup: {error}"
            return result
        matching_ids = []
        for document in documents:
            document_id = str(document.get("id") or "").strip() if isinstance(document, dict) else ""
            document_name = self._normalize_document_name(self._document_name(document))
            if document_id and document_name in target_names:
                matching_ids.append(document_id)
        if not matching_ids:
            return self._empty_delete_result()
        return self.delete_documents(matching_ids)

    def get_dataset(self):
        payload = self._get("/api/v1/datasets", params={"id": self.dataset_id})
        datasets = self._as_list(self._payload_data(payload))
        return datasets[0] if datasets else {}

    def configure_markdown_defaults(self):
        dataset = self.get_dataset()
        self._put(
            f"/api/v1/datasets/{self.dataset_id}",
            json={
                "name": dataset.get("name") or self.dataset_id,
                "chunk_method": DEFAULT_MARKDOWN_CHUNK_METHOD,
                "parser_config": DEFAULT_MARKDOWN_PARSER_CONFIG,
            },
            headers={"Content-Type": "application/json"},
        )

    def configure_markdown_documents(self, documents):
        configured = []
        for item in documents or []:
            if not isinstance(item, dict):
                continue
            document_id = str(item.get("id") or "").strip()
            name = str(item.get("name") or "")
            suffix = str(item.get("suffix") or "").lower().strip(".")
            if not document_id:
                continue
            if suffix != "md" and not name.lower().endswith(".md"):
                continue
            payload = {
                "chunk_method": DEFAULT_MARKDOWN_CHUNK_METHOD,
                "parser_config": DEFAULT_MARKDOWN_PARSER_CONFIG,
            }
            if name:
                payload["name"] = name
            self._put(
                f"/api/v1/datasets/{self.dataset_id}/documents/{document_id}",
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            configured.append(document_id)
        return configured

    def _prepare_upload_document(self, document, index):
        text = str(document.get("text") or "")
        original_name = str(document.get("name") or f"knowbook-{index + 1}.md")
        is_markdown = _is_markdown_filename(original_name)
        upload_name = _txt_upload_name(original_name, f"knowbook-{index + 1}") if is_markdown else original_name
        content_type = "text/plain" if is_markdown else "text/markdown"
        return {
            "text": text,
            "original_name": original_name,
            "upload_name": upload_name,
            "content_type": content_type,
            "is_markdown": is_markdown,
        }

    def _upload_files_from_prepared(self, prepared_documents):
        files = []
        for prepared in prepared_documents:
            files.append(
                (
                    "file",
                    (
                        prepared["upload_name"],
                        prepared["text"].encode("utf-8"),
                        prepared["content_type"],
                    ),
                )
            )
        return files

    def _with_unique_upload_names(self, prepared_documents):
        nonce = int(time.time() * 1000)
        unique = []
        for index, prepared in enumerate(prepared_documents or []):
            item = dict(prepared)
            stem, ext = os.path.splitext(item.get("upload_name") or f"knowbook-{index + 1}.txt")
            item["upload_name"] = f"{stem}__kb_{nonce}_{index + 1}{ext or '.txt'}"
            unique.append(item)
        return unique

    def configure_uploaded_documents(self, uploaded, prepared_documents):
        configured = []
        for index, item in enumerate(uploaded or []):
            prepared = prepared_documents[index] if index < len(prepared_documents) else {}
            should_configure = bool(prepared.get("is_markdown"))
            if not should_configure:
                continue
            document_id = str(item.get("id") or "").strip()
            if not document_id:
                continue
            payload = {
                "name": prepared.get("upload_name") or item.get("name") or f"knowbook-{index + 1}.txt",
                "chunk_method": DEFAULT_MARKDOWN_CHUNK_METHOD,
                "parser_config": DEFAULT_MARKDOWN_PARSER_CONFIG,
            }
            self._put(
                f"/api/v1/datasets/{self.dataset_id}/documents/{document_id}",
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            configured.append(document_id)
        return configured

    def wait_for_documents(self, document_ids):
        target_ids = set(self._normalize_document_ids(document_ids))
        if not target_ids:
            return {"ready": True, "status": "ready", "documents": [], "error": None}

        deadline = time.time() + max(0, float(self.ready_timeout))
        last_documents = []
        while True:
            documents = self.list_documents()
            watched = [item for item in documents if str(item.get("id") or "") in target_ids]
            last_documents = watched or last_documents
            states = [self._document_state(item) for item in watched]
            if watched and states and all(state == "ready" for state in states):
                return {"ready": True, "status": "ready", "documents": watched, "error": None}
            if watched and any(state == "failed" for state in states):
                failed_ids = [str(item.get("id") or "") for item in watched if self._document_state(item) == "failed"]
                return {
                    "ready": False,
                    "status": "failed",
                    "documents": watched,
                    "error": f"RAGFlow parsing failed for documents: {', '.join(failed_ids)}",
                }
            if time.time() >= deadline:
                return {
                    "ready": False,
                    "status": "processing",
                    "documents": last_documents,
                    "error": "RAGFlow is still parsing the uploaded documents.",
                }
            time.sleep(max(0, float(self.poll_interval)))

    def ingest_documents(self, documents, replace_document_ids=None):
        prepared_documents = []
        for index, document in enumerate(documents or []):
            prepared = self._prepare_upload_document(document, index)
            if not prepared["text"].strip():
                continue
            prepared_documents.append(prepared)

        if not prepared_documents:
            return {"documentIds": [], "documents": [], "deletedDocumentIds": [], "ready": True, "status": "ready", "error": None}

        deleted = self._merge_delete_results(
            self.delete_documents(replace_document_ids),
            self.delete_documents_by_names([item["upload_name"] for item in prepared_documents]),
        )
        self.configure_markdown_defaults()

        try:
            upload = self._post(
                f"/api/v1/datasets/{self.dataset_id}/documents",
                files=self._upload_files_from_prepared(prepared_documents),
            )
        except RAGFlowError as error:
            if not self._is_duplicate_document_name_error(error):
                raise
            prepared_documents = self._with_unique_upload_names(prepared_documents)
            upload = self._post(
                f"/api/v1/datasets/{self.dataset_id}/documents",
                files=self._upload_files_from_prepared(prepared_documents),
            )
            duplicate_warning = f"Retried RAGFlow upload with unique file names after duplicate-name conflict: {error}"
            deleted["warning"] = " | ".join([item for item in [deleted.get("warning"), duplicate_warning] if item])

        uploaded = self._as_list(self._payload_data(upload))
        if not uploaded and isinstance(self._payload_data(upload), dict):
            uploaded = [self._payload_data(upload)]

        self.configure_uploaded_documents(uploaded, prepared_documents)

        document_ids = [item.get("id") for item in uploaded if isinstance(item, dict) and item.get("id")]
        if document_ids:
            self._post(
                f"/api/v1/datasets/{self.dataset_id}/chunks",
                json={"document_ids": document_ids},
                headers={"Content-Type": "application/json"},
            )

        ready_state = self.wait_for_documents(document_ids)
        return {
            "documentIds": document_ids,
            "documents": uploaded,
            "deletedDocumentIds": deleted["deletedDocumentIds"],
            "skippedDeleteDocumentIds": deleted.get("skippedDocumentIds", []),
            "deleteWarning": deleted.get("warning"),
            "ready": ready_state["ready"],
            "status": ready_state["status"],
            "error": ready_state["error"],
        }

    def retrieve_chunks(
        self,
        question,
        document_ids=None,
        page=1,
        page_size=10,
        similarity_threshold=0.2,
        vector_similarity_weight=0.3,
        top_k=1024,
        keyword=False,
        rerank_id=None,
    ):
        payload = {
            "question": question,
            "dataset_ids": [self.dataset_id],
            "document_ids": self._normalize_document_ids(document_ids),
            "page": page,
            "page_size": page_size,
            "similarity_threshold": similarity_threshold,
            "vector_similarity_weight": vector_similarity_weight,
            "top_k": top_k,
            "keyword": keyword,
        }
        if rerank_id:
            payload["rerank_id"] = rerank_id
        response = self._post(
            "/api/v1/retrieval",
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        data = self._payload_data(response)
        return self._to_retrieved(self._as_list(data), question=question)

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
            "retrieved": self._to_retrieved(references, question=question),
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

    def _extract_page(self, item, index):
        page = item.get("page") or item.get("page_num") or item.get("page_number") or 1
        if isinstance(page, list):
            page = page[0] if page else 1
        return page

    def _to_citations(self, references):
        citations = []
        for index, item in enumerate(references or []):
            if not isinstance(item, dict):
                continue
            page = self._extract_page(item, index)
            text = item.get("quote") or item.get("content") or item.get("text") or item.get("highlight") or ""
            citations.append({
                "source": item.get("source") or item.get("docnm_kwd") or item.get("document_name") or item.get("document_keyword") or f"RAGFlow 文档 {index + 1}",
                "page": page,
                "chunkIndex": item.get("chunkIndex") or item.get("chunk_id") or index + 1,
                "score": item.get("score") or item.get("similarity") or item.get("vector_similarity") or 0,
                "quote": text[:160],
                "concepts": _concept_tags(item, "", text),
            })
        return citations

    def _to_retrieved(self, references, question=""):
        retrieved = []
        for index, item in enumerate(references or []):
            if not isinstance(item, dict):
                continue
            text = item.get("content") or item.get("text") or item.get("quote") or item.get("highlight") or ""
            matched_terms = item.get("important_keywords") or item.get("keywords") or _matched_terms(question, text)
            retrieved.append({
                "id": item.get("id") or item.get("chunk_id") or f"ragflow-chunk-{index + 1}",
                "source": item.get("source") or item.get("docnm_kwd") or item.get("document_name") or item.get("document_keyword") or f"RAGFlow ??? {index + 1}",
                "page": self._extract_page(item, index),
                "chunkIndex": item.get("chunkIndex") or item.get("chunk_id") or index + 1,
                "text": text,
                "score": item.get("score") or item.get("similarity") or item.get("vector_similarity") or 0,
                "matchedTerms": matched_terms,
                "concepts": _concept_tags(item, question, text),
                "documentId": item.get("document_id") or item.get("doc_id"),
            })
        return retrieved
