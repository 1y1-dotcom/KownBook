import os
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

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        if url.endswith("/documents"):
            return FakeResponse({"code": 0, "data": [{"id": "doc-ragflow-1", "name": "lesson.md"}]})
        if url.endswith("/chunks"):
            return FakeResponse({"code": 0})
        if url.endswith("/chats_openai/chat-1/chat/completions"):
            return FakeResponse(
                {
                    "code": 0,
                    "data": {
                        "answer": "RAGFlow 返回的真实回答。",
                        "reference": {
                            "chunks": [
                                {
                                    "docnm_kwd": "lesson.md",
                                    "content": "RAGFlow 引用片段",
                                    "page_num": [2],
                                    "similarity": 0.91,
                                }
                            ]
                        },
                    },
                }
            )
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

    def test_ingest_documents_uploads_then_starts_parsing(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        client = RAGFlowClient("http://ragflow.local", "secret", "dataset-1", "chat-1", session=session)
        result = client.ingest_documents([{"name": "lesson.md", "text": "RAGFlow course note"}])

        self.assertEqual(result["documentIds"], ["doc-ragflow-1"])
        upload_call = session.calls[0]
        parse_call = session.calls[1]
        self.assertEqual(upload_call[1], "http://ragflow.local/api/v1/datasets/dataset-1/documents")
        self.assertEqual(parse_call[1], "http://ragflow.local/api/v1/datasets/dataset-1/chunks")
        self.assertEqual(parse_call[2]["json"], {"document_ids": ["doc-ragflow-1"]})
        self.assertEqual(upload_call[2]["headers"]["Authorization"], "Bearer secret")
        self.assertEqual(upload_call[2]["files"][0][0], "file")

    def test_ask_returns_knowbook_answer_payload_with_citations(self):
        from knowbook_api.ragflow_client import RAGFlowClient

        session = FakeSession()
        client = RAGFlowClient("http://ragflow.local/", "secret", "dataset-1", "chat-1", session=session)
        answer = client.ask("RAGFlow 怎么回答？")

        chat_call = session.calls[0]
        self.assertEqual(chat_call[1], "http://ragflow.local/api/v1/chats_openai/chat-1/chat/completions")
        self.assertEqual(chat_call[2]["json"]["stream"], False)
        self.assertEqual(chat_call[2]["json"]["model"], "chat-1")
        self.assertEqual(answer["answer"], "RAGFlow 返回的真实回答。")
        self.assertEqual(answer["citations"][0]["source"], "lesson.md")
        self.assertEqual(answer["citations"][0]["page"], 2)
        self.assertEqual(answer["retrieved"][0]["text"], "RAGFlow 引用片段")


if __name__ == "__main__":
    unittest.main()
