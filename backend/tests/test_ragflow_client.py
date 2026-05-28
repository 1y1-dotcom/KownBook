import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.text)


class FakeSession:
    def __init__(self):
        self.calls = []
        self.document_states = []

    def request(self, method, url, **kwargs):
        self.calls.append((method.upper(), url, kwargs))
        method = method.upper()
        if method == "GET" and url.endswith("/datasets"):
            return FakeResponse({"code": 0, "data": [{"id": "dataset-1", "name": "KnowBook"}]})
        if method == "PUT" and url.endswith("/datasets/dataset-1"):
            return FakeResponse({"code": 0, "data": {"id": "dataset-1", "chunk_method": "book"}})
        if method == "DELETE" and url.endswith("/documents"):
            return FakeResponse({"code": 0})
        if method == "POST" and url.endswith("/documents"):
            return FakeResponse({"code": 0, "data": [{"id": "doc-ragflow-1", "name": "lesson.txt"}]})
        if method == "PUT" and url.endswith("/documents/doc-ragflow-1"):
            return FakeResponse({"code": 0, "data": {"id": "doc-ragflow-1", "name": "lesson.txt", "chunk_method": "book"}})
        if method == "POST" and url.endswith("/chunks"):
            return FakeResponse({"code": 0})
        if method == "GET" and url.endswith("/documents"):
            if kwargs.get("params", {}).get("page_size") == 1000:
                return FakeResponse({"code": 0, "data": {"docs": []}})
            state = self.document_states.pop(0) if self.document_states else "done"
            return FakeResponse({"code": 0, "data": {"docs": [{"id": "doc-ragflow-1", "run": state}]}})
        if method == "POST" and url.endswith("/retrieval"):
            return FakeResponse(
                {
                    "code": 0,
                    "data": {
                        "chunks": [
                            {
                                "chunk_id": "chunk-1",
                                "document_id": "doc-ragflow-1",
                                "document_name": "lesson.md",
                                "content": "RAGFlow retrieved chunk",
                                "page": 2,
                                "similarity": 0.91,
                                "important_keywords": ["tcp", "handshake"],
                            }
                        ]
                    },
                }
            )
        if method == "POST" and url.endswith("/chats_openai/chat-1/chat/completions"):
            return FakeResponse(
                {
                    "code": 0,
                    "data": {
                        "answer": "RAGFlow returned a grounded answer.",
                        "reference": {
                            "chunks": [
                                {
                                    "docnm_kwd": "lesson.md",
                                    "content": "RAGFlow cited chunk",
                                    "page_num": [2],
                                    "similarity": 0.91,
                                }
                            ]
                        },
                    },
                }
            )
        return FakeResponse({"code": 404, "message": "unexpected"}, status_code=404)


class RetrievalWithoutKeywordsSession(FakeSession):
    def request(self, method, url, **kwargs):
        self.calls.append((method.upper(), url, kwargs))
        if method.upper() == "POST" and url.endswith("/retrieval"):
            return FakeResponse(
                {
                    "code": 0,
                    "data": {
                        "chunks": [
                            {
                                "chunk_id": "chunk-2",
                                "document_id": "doc-ragflow-1",
                                "document_name": "lesson.md",
                                "content": "TCP three-way handshake confirms both directions before a connection starts.",
                                "page": 1,
                                "similarity": 0.88,
                            }
                        ]
                    },
                }
            )
        return super().request(method, url, **kwargs)


class StaleDeleteSession(FakeSession):
    def request(self, method, url, **kwargs):
        if method.upper() == "DELETE" and url.endswith("/documents"):
            self.calls.append((method.upper(), url, kwargs))
            return FakeResponse(
                {
                    "code": 102,
                    "message": "These documents do not belong to dataset dataset-1 or Document not found: old-doc-missing",
                }
            )
        return super().request(method, url, **kwargs)


class SameNameCleanupSession(FakeSession):
    def __init__(self):
        super().__init__()
        self.uploaded = False

    def request(self, method, url, **kwargs):
        self.calls.append((method.upper(), url, kwargs))
        method = method.upper()
        if method == "GET" and url.endswith("/datasets"):
            return FakeResponse({"code": 0, "data": [{"id": "dataset-1", "name": "KnowBook"}]})
        if method == "GET" and url.endswith("/documents"):
            if not self.uploaded:
                return FakeResponse({"code": 0, "data": {"docs": [{"id": "old-doc-same-name", "name": "lesson.txt"}]}})
            return FakeResponse({"code": 0, "data": {"docs": [{"id": "doc-ragflow-1", "name": "lesson.txt", "run": "done"}]}})
        if method == "DELETE" and url.endswith("/documents"):
            return FakeResponse({"code": 0})
        if method == "PUT" and url.endswith("/datasets/dataset-1"):
            return FakeResponse({"code": 0, "data": {"id": "dataset-1", "chunk_method": "book"}})
        if method == "POST" and url.endswith("/documents"):
            self.uploaded = True
            return FakeResponse({"code": 0, "data": [{"id": "doc-ragflow-1", "name": "lesson.txt"}]})
        if method == "PUT" and url.endswith("/documents/doc-ragflow-1"):
            return FakeResponse({"code": 0, "data": {"id": "doc-ragflow-1", "name": "lesson.txt", "chunk_method": "book"}})
        if method == "POST" and url.endswith("/chunks"):
            return FakeResponse({"code": 0})
        return FakeResponse({"code": 404, "message": "unexpected"}, status_code=404)


class DuplicateNameRetrySession(FakeSession):
    def __init__(self):
        super().__init__()
        self.upload_attempts = 0

    def request(self, method, url, **kwargs):
        self.calls.append((method.upper(), url, kwargs))
        method = method.upper()
        if method == "GET" and url.endswith("/datasets"):
            return FakeResponse({"code": 0, "data": [{"id": "dataset-1", "name": "KnowBook"}]})
        if method == "GET" and url.endswith("/documents"):
            return FakeResponse({"code": 0, "data": {"docs": [{"id": "doc-ragflow-1", "name": "lesson.txt", "run": "done"}]}})
        if method == "DELETE" and url.endswith("/documents"):
            return FakeResponse({"code": 0})
        if method == "PUT" and url.endswith("/datasets/dataset-1"):
            return FakeResponse({"code": 0, "data": {"id": "dataset-1", "chunk_method": "book"}})
        if method == "POST" and url.endswith("/documents"):
            self.upload_attempts += 1
            if self.upload_attempts == 1:
                return FakeResponse({"code": 102, "message": "Duplicated document name in the same dataset."})
            uploaded_name = kwargs["files"][0][1][0]
            return FakeResponse({"code": 0, "data": [{"id": "doc-ragflow-1", "name": uploaded_name}]})
        if method == "PUT" and url.endswith("/documents/doc-ragflow-1"):
            return FakeResponse({"code": 0, "data": {"id": "doc-ragflow-1", "name": kwargs["json"].get("name"), "chunk_method": "book"}})
        if method == "POST" and url.endswith("/chunks"):
            return FakeResponse({"code": 0})
        return FakeResponse({"code": 404, "message": "unexpected"}, status_code=404)


class RAGFlowClientTests(unittest.TestCase):
    def test_from_env_requires_all_connection_settings(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        self.assertIsNone(RAGFlowClient.from_env({}))
        self.assertIsNotNone(
            RAGFlowClient.from_env(
                {
                    "RAGFLOW_BASE_URL": "http://127.0.0.1:9380",
                    "RAGFLOW_API_KEY": "key",
                    "RAGFLOW_DATASET_ID": "dataset",
                    "RAGFLOW_CHAT_ID": "chat",
                },
                session=FakeSession(),
            )
        )

    def test_ingest_documents_uploads_replaces_old_docs_and_waits_until_ready(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        session.document_states = ["processing", "done"]
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=1,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}], replace_document_ids=["old-doc-1"])

        self.assertEqual(result["documentIds"], ["doc-ragflow-1"])
        self.assertEqual(result["deletedDocumentIds"], ["old-doc-1"])
        self.assertTrue(result["ready"])
        self.assertEqual(result["status"], "ready")
        self.assertEqual(session.calls[0][0], "DELETE")
        self.assertEqual(session.calls[0][1], "http://ragflow.local/api/v1/datasets/dataset-1/documents")
        self.assertEqual(session.calls[0][2]["json"], {"ids": ["old-doc-1"]})
        dataset_put = next(call for call in session.calls if call[0] == "PUT" and call[1].endswith("/datasets/dataset-1"))
        upload_call = next(call for call in session.calls if call[0] == "POST" and call[1].endswith("/documents"))
        config_call = next(call for call in session.calls if call[0] == "PUT" and call[1].endswith("/documents/doc-ragflow-1"))
        self.assertEqual(upload_call[2]["files"][0][1][0], "lesson.txt")
        self.assertEqual(upload_call[2]["files"][0][1][2], "text/plain")
        self.assertEqual(dataset_put[2]["json"]["chunk_method"], "book")
        self.assertFalse(dataset_put[2]["json"]["parser_config"]["graphrag"]["use_graphrag"])
        self.assertEqual(config_call[2]["json"]["chunk_method"], "book")
        self.assertEqual(config_call[2]["json"]["name"], "lesson.txt")

    def test_ingest_documents_deletes_existing_same_name_before_upload(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = SameNameCleanupSession()
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=1,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}])

        self.assertEqual(result["documentIds"], ["doc-ragflow-1"])
        self.assertIn("old-doc-same-name", result["deletedDocumentIds"])
        same_name_delete = next(
            call for call in session.calls
            if call[0] == "DELETE" and call[2].get("json") == {"ids": ["old-doc-same-name"]}
        )
        self.assertTrue(same_name_delete)

    def test_ingest_documents_retries_duplicate_name_with_unique_upload_name(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = DuplicateNameRetrySession()
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=1,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}])
        upload_calls = [call for call in session.calls if call[0] == "POST" and call[1].endswith("/documents")]

        self.assertEqual(len(upload_calls), 2)
        self.assertEqual(upload_calls[0][2]["files"][0][1][0], "lesson.txt")
        self.assertRegex(upload_calls[1][2]["files"][0][1][0], r"lesson__kb_\d+_1\.txt")
        self.assertIn("duplicate-name conflict", result["deleteWarning"])
        self.assertTrue(result["ready"])

    def test_ingest_documents_skips_stale_replace_ids_and_still_uploads(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = StaleDeleteSession()
        session.document_states = ["done"]
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=1,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}], replace_document_ids=["old-doc-missing"])

        self.assertEqual(result["documentIds"], ["doc-ragflow-1"])
        self.assertEqual(result["deletedDocumentIds"], [])
        self.assertEqual(result["skippedDeleteDocumentIds"], ["old-doc-missing"])
        self.assertIn("Skipped stale RAGFlow document cleanup", result["deleteWarning"])
        self.assertTrue(result["ready"])
        self.assertEqual(session.calls[0][0], "DELETE")
        self.assertTrue(any(call[0] == "POST" and call[1].endswith("/documents") for call in session.calls))

    def test_ingest_documents_returns_processing_when_ready_timeout_expires(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        session.document_states = ["processing"]
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=0,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}])

        self.assertFalse(result["ready"])
        self.assertEqual(result["status"], "processing")
        self.assertIn("still parsing", result["error"])

    def test_ingest_documents_returns_failed_when_document_parse_fails(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        session.document_states = ["failed"]
        client = RAGFlowClient(
            "http://ragflow.local",
            "secret",
            "dataset-1",
            "chat-1",
            session=session,
            ready_timeout=0,
            poll_interval=0,
        )
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}])

        self.assertFalse(result["ready"])
        self.assertEqual(result["status"], "failed")
        self.assertIn("doc-ragflow-1", result["error"])

    def test_retrieve_chunks_normalizes_ragflow_response(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        client = RAGFlowClient("http://ragflow.local", "secret", "dataset-1", "chat-1", session=session)
        retrieved = client.retrieve_chunks("How does TCP work?", document_ids=["doc-ragflow-1"])

        call = session.calls[0]
        self.assertEqual(call[1], "http://ragflow.local/api/v1/retrieval")
        self.assertEqual(call[2]["json"]["dataset_ids"], ["dataset-1"])
        self.assertEqual(call[2]["json"]["document_ids"], ["doc-ragflow-1"])
        self.assertEqual(retrieved[0]["id"], "chunk-1")
        self.assertEqual(retrieved[0]["source"], "lesson.md")
        self.assertEqual(retrieved[0]["page"], 2)
        self.assertEqual(retrieved[0]["matchedTerms"], ["tcp", "handshake"])
        self.assertEqual(retrieved[0]["concepts"], ["tcp", "handshake"])

    def test_retrieve_chunks_derives_matched_terms_when_ragflow_omits_keywords(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = RetrievalWithoutKeywordsSession()
        client = RAGFlowClient("http://ragflow.local", "secret", "dataset-1", "chat-1", session=session)
        retrieved = client.retrieve_chunks("Why does TCP need a three-way handshake?", document_ids=["doc-ragflow-1"])

        self.assertIn("tcp", retrieved[0]["matchedTerms"])
        self.assertTrue(any(term in {"three", "three-way", "handshake"} for term in retrieved[0]["matchedTerms"]))
        self.assertIn("tcp", retrieved[0]["concepts"])

    def test_ask_returns_knowbook_answer_payload_with_citations(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        client = RAGFlowClient("http://ragflow.local/", "secret", "dataset-1", "chat-1", session=session)
        answer = client.ask("How does RAGFlow answer?")

        chat_call = session.calls[0]
        self.assertEqual(chat_call[1], "http://ragflow.local/api/v1/chats_openai/chat-1/chat/completions")
        self.assertEqual(chat_call[2]["json"]["stream"], False)
        self.assertEqual(chat_call[2]["json"]["model"], "chat-1")
        self.assertEqual(answer["answer"], "RAGFlow returned a grounded answer.")
        self.assertEqual(answer["citations"][0]["source"], "lesson.md")
        self.assertEqual(answer["citations"][0]["page"], 2)
        self.assertIn("ragflow", answer["citations"][0]["concepts"])
        self.assertEqual(answer["retrieved"][0]["text"], "RAGFlow cited chunk")


if __name__ == "__main__":
    unittest.main()
