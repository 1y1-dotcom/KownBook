import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "knowbook_api.settings")


class KnowBookDjangoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import django

        django.setup()
        from django.test import Client

        cls.client = Client()

    def test_health_endpoint(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("Django", payload["engine"])

    def test_ingest_endpoint_returns_knowledge_base_and_graph(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "RAGFlow extracts graph terms. TCP handshake confirms both directions. DeepTutor tracks weak nodes.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["knowledgeBase"]["stats"]["documents"], 1)
        self.assertGreaterEqual(len(payload["graph"]["nodes"]), 1)

    def test_ingest_endpoint_accepts_chunk_options_and_clamps_invalid_values(self):
        text = " ".join([f"Sentence {index} explains TCP and retrieval." for index in range(1, 18)])

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            compact = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [{"name": "network.md", "text": text}],
                        "chunkSize": 180,
                        "overlap": 400,
                    }
                ),
                content_type="application/json",
            )
            wide = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [{"name": "network.md", "text": text}],
                        "chunkSize": 2000,
                        "overlap": 400,
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(compact.status_code, 200)
        self.assertEqual(wide.status_code, 200)
        compact_payload = compact.json()
        wide_payload = wide.json()
        self.assertGreater(compact_payload["knowledgeBase"]["stats"]["chunks"], wide_payload["knowledgeBase"]["stats"]["chunks"])
        self.assertGreaterEqual(compact_payload["knowledgeBase"]["stats"]["chunks"], 2)
        self.assertEqual(wide_payload["knowledgeBase"]["stats"]["documents"], 1)

    def test_ingest_endpoint_uses_auto_semantic_chunking_without_manual_options(self):
        text = (
            "# TCP handshake\n"
            "TCP confirms sender and receiver readiness before data exchange.\n\n"
            "# RAG retrieval\n"
            "RAG retrieves grounded chunks before the model writes an answer."
        )

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "auto.md", "text": text}]}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["knowledgeBase"]["chunkOptions"]["mode"], "auto_semantic")
        self.assertTrue(payload["knowledgeBase"]["chunkOptions"]["semantic"])
        self.assertNotIn("chunkSize", payload["knowledgeBase"]["chunkOptions"])
        self.assertNotIn("overlap", payload["knowledgeBase"]["chunkOptions"])
        self.assertGreaterEqual(payload["knowledgeBase"]["stats"]["chunks"], 1)

    def test_ask_endpoint_returns_error_without_ragflow_and_llm(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP handshake confirms both directions. RAG answers should keep citations.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "Why does TCP need three handshakes?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("LLM", response.json()["error"])

    def test_ingest_endpoint_returns_ragflow_ready_state(self):
        class FakeRAGFlowClient:
            def ingest_documents(self, documents, replace_document_ids=None):
                return {
                    "documentIds": ["rag-doc-1"],
                    "documents": [{"id": "rag-doc-1", "name": documents[0]["name"]}],
                    "deletedDocumentIds": replace_document_ids or [],
                    "ready": True,
                    "status": "ready",
                    "error": None,
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=FakeRAGFlowClient()), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP handshake confirms both directions.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ragflow"]["enabled"])
        self.assertTrue(payload["ragflow"]["ready"])
        self.assertEqual(payload["ragflow"]["status"], "ready")
        self.assertEqual(payload["ragflow"]["documentIds"], ["rag-doc-1"])

    def test_ingest_endpoint_replaces_previous_ragflow_documents(self):
        class FakeRAGFlowClient:
            def __init__(self):
                self.replace_calls = []

            def ingest_documents(self, documents, replace_document_ids=None):
                self.replace_calls.append(list(replace_document_ids or []))
                return {
                    "documentIds": [f"rag-doc-{len(self.replace_calls)}"],
                    "documents": [],
                    "deletedDocumentIds": replace_document_ids or [],
                    "ready": True,
                    "status": "ready",
                    "error": None,
                }

        fake = FakeRAGFlowClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=fake), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "a.md", "text": "A content"}]}),
                content_type="application/json",
            )
            response = self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "b.md", "text": "B content"}]}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(fake.replace_calls[0], [])
        self.assertEqual(fake.replace_calls[1], ["rag-doc-1"])

    def test_ask_endpoint_blocks_while_ragflow_is_indexing(self):
        class FakeRAGFlowClient:
            def ingest_documents(self, documents, replace_document_ids=None):
                return {
                    "documentIds": ["rag-doc-1"],
                    "documents": [],
                    "deletedDocumentIds": replace_document_ids or [],
                    "ready": False,
                    "status": "processing",
                    "error": "still parsing",
                }

            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                raise AssertionError("retrieve_chunks should not be called while indexing")

        with patch("knowbook_api.views.get_ragflow_client", return_value=FakeRAGFlowClient()), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "network.md", "text": "TCP handshake confirms both directions."}]}),
                content_type="application/json",
            )
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "Why does TCP need three handshakes?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 409)
        payload = response.json()
        self.assertIn("still indexing", payload["error"])
        self.assertEqual(payload["retrieval"]["readyState"], "processing")

    def test_ask_endpoint_prefers_ragflow_retrieval_then_llm(self):
        class FakeRAGFlowClient:
            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                self.document_ids = list(document_ids or [])
                self.page_sizes = getattr(self, "page_sizes", [])
                self.page_sizes.append(page_size)
                return [{"id": "r1", "source": "ragflow.md", "page": 1, "chunkIndex": 1, "text": "quote", "score": 0.9}]

            def ask(self, question):
                raise AssertionError("chat fallback should not be used when LLM is configured")

        class FakeLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": f"LLM with KB answer for {question}",
                    "fromKnowledgeBase": "retrieved ragflow chunk",
                    "modelSupplement": "model expansion",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": [],
                    "engine": "llm_with_kb",
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "network.md", "text": "TCP handshake confirms both directions."}]}),
                content_type="application/json",
            )

        fake = FakeRAGFlowClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=fake), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            from knowbook_api.views import STATE

            STATE["ragflow"] = {"enabled": True, "ready": True, "status": "ready", "documentIds": ["rag-doc-1"], "error": None}
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "RAGFlow"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("LLM with KB answer", payload["answer"]["answer"])
        self.assertEqual(payload["answer"]["engine"], "llm_with_kb")
        self.assertEqual(payload["retrieval"]["engine"], "ragflow")
        self.assertEqual(payload["retrieval"]["mode"], "ragflow_retrieval_llm")
        self.assertEqual(payload["retrieval"]["retrievedCount"], 1)
        self.assertEqual(payload["retrieval"]["profile"], "fast_path_single_pass")
        self.assertEqual(payload["answer"]["retrieved"][0]["concepts"], ["quote"])
        self.assertEqual(payload["answer"]["citations"][0]["concepts"], ["quote"])
        self.assertEqual(fake.document_ids, ["rag-doc-1"])
        self.assertEqual(fake.page_sizes, [4])

    def test_ask_endpoint_retries_with_broader_ragflow_search_when_fast_path_misses(self):
        class FakeRAGFlowClient:
            def __init__(self):
                self.calls = []

            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                self.calls.append({"page_size": page_size, "top_k": top_k, "similarity_threshold": similarity_threshold})
                if len(self.calls) == 1:
                    return []
                return [{"id": "r2", "source": "ragflow.md", "page": 1, "chunkIndex": 2, "text": "broader quote", "score": 0.88}]

            def ask(self, question):
                raise AssertionError("chat fallback should not be used when LLM is configured")

        class FakeLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": f"LLM with KB answer for {question}",
                    "fromKnowledgeBase": "retrieved ragflow chunk",
                    "modelSupplement": "model expansion",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": [],
                    "engine": "llm_with_kb",
                }

        fake = FakeRAGFlowClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=fake), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            from knowbook_api.views import STATE

            STATE["ragflow"] = {"enabled": True, "ready": True, "status": "ready", "documentIds": ["rag-doc-1"], "error": None}
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "RAGFlow retry"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["retrieval"]["profile"], "fast_path_broad_retry")
        self.assertEqual(fake.calls[0]["page_size"], 4)
        self.assertEqual(fake.calls[1]["page_size"], 8)

    def test_ask_endpoint_falls_back_to_local_llm_when_ragflow_retrieval_fails(self):
        from knowbook_api.ragflow_client import RAGFlowError

        class BrokenRAGFlowClient:
            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                raise RAGFlowError("ragflow unavailable")

        class FakeLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": f"LLM fallback answer for {question}",
                    "fromKnowledgeBase": "fallback grounding",
                    "modelSupplement": "fallback supplement",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": [],
                    "engine": "llm_with_kb",
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP handshake confirms both directions. RAG answers should keep citations.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        with patch("knowbook_api.views.get_ragflow_client", return_value=BrokenRAGFlowClient()), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "RAGFlow"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("LLM fallback answer", payload["answer"]["answer"])
        self.assertEqual(payload["answer"]["engine"], "local_llm_fallback")
        self.assertEqual(payload["retrieval"]["mode"], "fallback_keyword_retrieval")
        self.assertEqual(payload["retrieval"]["engine"], "local")
        self.assertIn("ragflow unavailable", payload["retrieval"]["fallbackReason"])
        self.assertTrue(payload["answer"]["retrieved"][0]["concepts"])
        self.assertEqual(payload["answer"]["citations"][0]["concepts"], payload["answer"]["retrieved"][0]["concepts"])

    def test_ask_endpoint_does_not_silently_fallback_when_ragflow_returns_no_chunks(self):
        class EmptyRAGFlowClient:
            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                return []

        class FakeLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                raise AssertionError("LLM should not be called when RAGFlow retrieval misses")

        with patch("knowbook_api.views.get_ragflow_client", return_value=EmptyRAGFlowClient()), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            from knowbook_api.views import STATE

            STATE["ragflow"] = {"enabled": True, "ready": True, "status": "ready", "documentIds": ["rag-doc-1"], "error": None}
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "RAGFlow"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("did not retrieve any matching", payload["answer"]["answer"])
        self.assertEqual(payload["retrieval"]["engine"], "ragflow")
        self.assertEqual(payload["retrieval"]["retrievedCount"], 0)

    def test_ask_endpoint_uses_ragflow_chat_when_llm_missing(self):
        class FakeRAGFlowClient:
            def retrieve_chunks(self, question, document_ids=None, page_size=8, top_k=256, similarity_threshold=0.18):
                return [{"id": "r1", "source": "ragflow.md", "page": 1, "chunkIndex": 1, "text": "quote", "score": 0.9}]

            def ask(self, question):
                return {
                    "answer": f"RAGFlow answer for {question}",
                    "citations": [{"source": "ragflow.md", "page": 1, "chunkIndex": 1, "score": 0.9, "quote": "quote"}],
                    "retrieved": [],
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=FakeRAGFlowClient()), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            from knowbook_api.views import STATE

            STATE["ragflow"] = {"enabled": True, "ready": True, "status": "ready", "documentIds": ["rag-doc-1"], "error": None}
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "RAGFlow"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("RAGFlow answer", payload["answer"]["answer"])
        self.assertEqual(payload["answer"]["engine"], "ragflow_primary")
        self.assertEqual(payload["retrieval"]["mode"], "ragflow_retrieval_chat_answer")
        self.assertTrue(payload["answer"]["retrieved"][0]["concepts"])
        self.assertTrue(payload["answer"]["citations"][0]["concepts"])

    def test_ask_endpoint_uses_configured_llm_client_for_local_rag(self):
        class FakeLLMClient:
            def generate_answer(self, question, retrieved):
                return f"LLM answer for {question} with {len(retrieved)} chunks"

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP handshake confirms both directions and syncs initial sequence numbers.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

            with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
                "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
            ):
                response = self.client.post(
                    "/api/ask",
                    data=json.dumps({"question": "Why does TCP need three handshakes?"}),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("LLM answer", payload["answer"]["answer"])
        self.assertEqual(payload["answer"]["engine"], "local_llm_fallback")

    def test_ingest_endpoint_returns_llm_enrichment_when_available(self):
        class FakeLLMClient:
            def generate_knowledge_enrichment(self, kb):
                return {
                    "summary": {
                        "title": "TCP 学习摘要",
                        "keyPoints": ["三次握手确认双方收发能力"],
                        "studyAdvice": ["先理解连接建立，再复习异常场景"],
                    },
                    "keywordIndex": [
                        {
                            "keyword": "TCP 三次握手",
                            "explanation": "连接建立过程",
                            "chunkIds": [kb["chunks"][0]["id"]],
                            "nodeIds": ["node-tcp"],
                        }
                    ],
                    "qaPairs": [
                        {
                            "question": "为什么需要三次握手？",
                            "answer": "用于确认双方收发能力并同步序列号。",
                            "chunkIds": [kb["chunks"][0]["id"]],
                        }
                    ],
                    "graph": {
                        "engine": "llm",
                        "categories": [{"name": "核心概念"}],
                        "nodes": [
                            {
                                "id": "node-tcp",
                                "name": "TCP 三次握手",
                                "type": "core",
                                "level": 1,
                                "summary": "连接建立的核心流程",
                                "keywords": ["TCP"],
                                "sourceChunkIds": [kb["chunks"][0]["id"]],
                                "importance": 0.95,
                            }
                        ],
                        "links": [],
                    },
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP 三次握手确认双方收发能力，并同步初始序列号。",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["aiStatus"]["enabled"])
        self.assertEqual(payload["summary"]["title"], "TCP 学习摘要")
        self.assertEqual(payload["keywordIndex"][0]["keyword"], "TCP 三次握手")
        self.assertEqual(payload["qaPairs"][0]["question"], "为什么需要三次握手？")
        self.assertEqual(payload["graph"]["nodes"][0]["sourceChunkIds"][0], "doc-1-chunk-1")

    def test_ingest_endpoint_keeps_local_graph_when_llm_enrichment_fails(self):
        from knowbook_api.ragflow_client import RAGFlowError

        class BrokenLLMClient:
            def generate_knowledge_enrichment(self, kb):
                raise RAGFlowError("model unavailable")

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=BrokenLLMClient()
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP handshake confirms both directions. RAG keeps citations.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["graph"]["nodes"])
        self.assertFalse(payload["aiStatus"]["enabled"])
        self.assertIn("model unavailable", payload["aiStatus"]["error"])

    def test_graph_explain_endpoint_uses_llm_once_then_cache(self):
        class FakeLLMClient:
            def __init__(self):
                self.calls = 0

            def generate_knowledge_enrichment(self, kb):
                chunk_id = kb["chunks"][0]["id"]
                return {
                    "summary": {"title": "网络基础"},
                    "keywordIndex": [],
                    "qaPairs": [],
                    "graph": {
                        "nodes": [
                            {
                                "id": "node-tcp",
                                "name": "TCP 三次握手",
                                "type": "core",
                                "level": 1,
                                "summary": "建立连接",
                                "keywords": ["TCP"],
                                "sourceChunkIds": [chunk_id],
                                "importance": 0.9,
                            }
                        ],
                        "links": [],
                    },
                }

            def explain_graph_node(self, node, neighbors, chunks):
                self.calls += 1
                return {
                    "nodeId": node["id"],
                    "title": node["name"],
                    "explanation": "三次握手用于确认双方收发能力。",
                    "relatedConcepts": [],
                    "commonMistakes": ["误以为两次即可完全确认双方状态"],
                    "suggestedQuestions": ["如果只有两次握手会怎样？"],
                    "citations": [{"source": chunks[0]["source"], "chunkIndex": chunks[0]["chunkIndex"]}],
                }

        fake = FakeLLMClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=fake
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "network.md", "text": "TCP 三次握手确认双方收发能力。"}]}),
                content_type="application/json",
            )
            first = self.client.post(
                "/api/graph/explain",
                data=json.dumps({"nodeId": "node-tcp"}),
                content_type="application/json",
            )
            second = self.client.post(
                "/api/graph/explain",
                data=json.dumps({"nodeId": "node-tcp"}),
                content_type="application/json",
            )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(fake.calls, 1)
        self.assertEqual(second.json()["title"], "TCP 三次握手")

    def test_practice_generate_endpoint_returns_node_bound_questions(self):
        class FakeLLMClient:
            def generate_practice_questions(self, kb, graph, count=5):
                return {
                    "questions": [
                        {
                            "id": "q1",
                            "nodeId": graph["nodes"][0]["id"],
                            "nodeName": graph["nodes"][0]["name"],
                            "question": "TCP 三次握手的作用是什么？",
                            "options": ["确认双方收发能力", "压缩图片", "解析域名", "渲染页面"],
                            "answerIndex": 0,
                            "explanation": "资料提到它确认双方收发能力。",
                            "expectedKeywords": ["TCP", "握手"],
                        }
                    ]
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "network.md", "text": "TCP 三次握手确认双方收发能力。"}]}),
                content_type="application/json",
            )
            with patch("knowbook_api.views.get_llm_client", return_value=FakeLLMClient()):
                response = self.client.post(
                    "/api/practice/generate",
                    data=json.dumps({"count": 1}),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["questions"][0]["answerIndex"], 0)
        self.assertTrue(payload["questions"][0]["nodeId"])

    def test_deep_ingest_uses_llm_semantic_chunks_and_layered_graph(self):
        class DeepLLMClient:
            def generate_semantic_knowledge_base(self, documents, chunk_options):
                return {
                    "chunks": [
                        {
                            "id": "ai-chunk-prefix-1d",
                            "title": "一维前缀和基础",
                            "concepts": ["一维前缀和", "区间和"],
                            "text": "一维前缀和用 pre[i] 记录前 i 项和。",
                            "purpose": "建立区间查询的基础模型",
                            "prerequisites": ["数组", "累加"],
                            "difficulty": "foundation",
                            "sourceSpans": [{"source": "algo.md", "start": 0, "end": 20}],
                        },
                        {
                            "id": "ai-chunk-prefix-variants",
                            "title": "前缀和高阶变体",
                            "concepts": ["二维前缀和", "差分数组", "前缀异或", "树上前缀和"],
                            "text": "二维前缀和、差分数组、前缀异或和树上前缀和都是前缀思想的延伸。",
                            "purpose": "把基础前缀思想迁移到多维、更新和树结构问题",
                            "prerequisites": ["一维前缀和"],
                            "difficulty": "extension",
                            "sourceSpans": [{"source": "algo.md", "start": 21, "end": 80}],
                        },
                    ]
                }

            def generate_knowledge_enrichment(self, kb):
                return {
                    "summary": {"title": "前缀和学习路径"},
                    "keywordIndex": [],
                    "qaPairs": [],
                    "graph": {
                        "nodes": [
                            {
                                "id": "node-prefix-1d",
                                "name": "一维前缀和",
                                "type": "foundation",
                                "level": 1,
                                "summary": "用累加数组快速回答区间和。",
                                "keywords": ["前缀和"],
                                "sourceChunkIds": ["ai-chunk-prefix-1d"],
                                "importance": 0.95,
                            },
                            {
                                "id": "node-prefix-2d",
                                "name": "二维前缀和",
                                "type": "extension",
                                "level": 2,
                                "summary": "把前缀思想扩展到矩阵区域查询。",
                                "keywords": ["二维前缀和"],
                                "sourceChunkIds": ["ai-chunk-prefix-variants"],
                                "importance": 0.85,
                            },
                            {
                                "id": "node-difference",
                                "name": "差分数组",
                                "type": "variant",
                                "level": 3,
                                "summary": "把区间更新转化为端点变化。",
                                "keywords": ["差分数组"],
                                "sourceChunkIds": ["ai-chunk-prefix-variants"],
                                "importance": 0.8,
                            },
                        ],
                        "links": [
                            {
                                "source": "node-prefix-1d",
                                "target": "node-prefix-2d",
                                "type": "extends",
                                "label": "扩展到二维",
                                "weight": 0.9,
                                "reason": "二维前缀和继承一维前缀和的累积思想。",
                            },
                            {
                                "source": "node-prefix-1d",
                                "target": "node-difference",
                                "type": "variant_of",
                                "label": "区间更新变体",
                                "weight": 0.8,
                                "reason": "差分数组和前缀和互为逆过程。",
                            },
                        ],
                        "depthProfile": ["foundation", "extension", "variant"],
                    },
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=DeepLLMClient()
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "algo.md",
                                "text": "一维前缀和可以快速求区间和。二维前缀和、差分数组、前缀异或和树上前缀和是常见延伸。",
                            }
                        ],
                        "chunkSize": 2000,
                        "overlap": 400,
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["chunkingMode"], "llm_semantic")
        self.assertEqual(payload["knowledgeBase"]["chunks"][0]["title"], "一维前缀和基础")
        self.assertNotEqual(
            len(payload["knowledgeBase"]["chunks"][0]["text"]),
            len(payload["knowledgeBase"]["chunks"][1]["text"]),
        )
        self.assertEqual(payload["graph"]["mode"], "chapter_learning_route")
        self.assertIn(payload["graph"]["links"][0]["type"], payload["graph"]["allowedRelationTypes"])
        self.assertIn("formula_or_algorithm", payload["graph"]["allowedNodeTypes"])
        self.assertEqual(payload["graph"]["nodes"][0]["sourceChunkIds"][0], "ai-chunk-prefix-1d")

    def test_ingest_returns_core_concepts_for_local_chunk_preview_and_graph(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "systems.md",
                                "text": "补码用于表示有符号整数。虚拟内存通过 MMU 完成地址翻译。memcpy 需要区分用户态与内核边界。",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["knowledgeBase"]["chunks"])
        first_chunk = payload["knowledgeBase"]["chunks"][0]
        self.assertTrue(first_chunk["concepts"])
        self.assertIn("补码", first_chunk["concepts"])
        self.assertIn("虚拟内存", first_chunk["concepts"])
        self.assertTrue(first_chunk["title"])
        self.assertEqual(first_chunk["difficulty"], "core")
        graph_names = {node["name"] for node in payload["graph"]["nodes"]}
        self.assertIn("补码", graph_names)
        self.assertIn("虚拟内存", graph_names)

    def test_ask_endpoint_requires_llm_when_answering(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "algo.md", "text": "一维前缀和用于快速求区间和。"}]}),
                content_type="application/json",
            )
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "前缀和有什么用？"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("LLM", response.json()["error"])

    def test_ask_endpoint_uses_llm_with_kb_and_model_supplement(self):
        class AnswerLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": "前缀和把重复区间求和变成 O(1) 查询。",
                    "fromKnowledgeBase": "资料提到一维前缀和用于快速求区间和。",
                    "modelSupplement": "模型补充：它也可以推广到二维前缀和、前缀异或和树上路径统计。",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": ["node-prefix-1d", "node-prefix-2d"],
                    "engine": "llm_with_kb",
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "algo.md", "text": "一维前缀和用于快速求区间和。二维前缀和是延伸。"}]}),
                content_type="application/json",
            )
        with patch("knowbook_api.views.get_llm_client", return_value=AnswerLLMClient()):
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "前缀和有什么用？"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["answer"]["engine"], "local_llm_fallback")
        self.assertIn("资料提到", payload["answer"]["fromKnowledgeBase"])
        self.assertIn("模型补充", payload["answer"]["modelSupplement"])

    def test_graph_explain_endpoint_returns_grounding_and_model_expansion(self):
        class ExplainLLMClient:
            def generate_knowledge_enrichment(self, kb):
                return {
                    "summary": {"title": "前缀和"},
                    "keywordIndex": [],
                    "qaPairs": [],
                    "graph": {
                        "nodes": [
                            {
                                "id": "node-prefix-1d",
                                "name": "一维前缀和",
                                "type": "foundation",
                                "level": 1,
                                "summary": "基础区间和模型",
                                "keywords": ["前缀和"],
                                "sourceChunkIds": [kb["chunks"][0]["id"]],
                                "importance": 1,
                            }
                        ],
                        "links": [],
                    },
                }

            def explain_graph_node(self, node, neighbors, chunks, path_context=None):
                return {
                    "nodeId": node["id"],
                    "title": node["name"],
                    "explanation": "一维前缀和是前缀体系的底层知识。",
                    "knowledgeBaseGrounding": "资料中说明它用于快速求区间和。",
                    "modelExpansion": "模型补充：它可推广到二维前缀和和树上前缀和。",
                    "learningPath": ["一维前缀和", "二维前缀和", "差分数组"],
                    "examples": ["pre[r]-pre[l-1]"],
                    "pitfalls": ["下标边界容易写错"],
                    "citations": [{"source": chunks[0]["source"], "chunkIndex": chunks[0]["chunkIndex"]}],
                }

        fake = ExplainLLMClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=fake
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps({"documents": [{"name": "algo.md", "text": "一维前缀和用于快速求区间和。"}]}),
                content_type="application/json",
            )
            response = self.client.post(
                "/api/graph/explain",
                data=json.dumps({"nodeId": "node-prefix-1d"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("资料中说明", payload["knowledgeBaseGrounding"])
        self.assertIn("模型补充", payload["modelExpansion"])
        self.assertEqual(payload["learningPath"][0], "一维前缀和")

    def test_practice_grade_endpoint_marks_weak_nodes(self):
        exercises = [
            {
                "id": "target-1",
                "nodeId": "node-tcp",
                "nodeName": "tcp",
                "expectedKeywords": ["tcp"],
            }
        ]
        response = self.client.post(
            "/api/practice/grade",
            data=json.dumps({"exercises": exercises, "answers": {"target-1": ""}}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("node-tcp", payload["weakNodeIds"])

    def test_ask_endpoint_returns_markdown_payload(self):
        class AnswerLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": "Prefix sums make repeated range queries O(1).",
                    "fromKnowledgeBase": "The uploaded note says prefix sums speed up range sums.",
                    "modelSupplement": "This idea extends to 2D prefix sums and xor variants.",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": ["node-prefix-1d", "node-prefix-2d"],
                    "engine": "llm_with_kb",
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "algo.md",
                                "text": "Prefix sums speed up repeated range-sum queries.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )
        with patch("knowbook_api.views.get_llm_client", return_value=AnswerLLMClient()):
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "What are prefix sums good for?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("## Answer", payload["answer"]["answerMd"])
        self.assertIn("## Knowledge Base Evidence", payload["answer"]["answerMd"])
        self.assertIn("## Model Supplement", payload["answer"]["answerMd"])

    def test_ask_endpoint_falls_back_to_grounding_when_answer_text_is_empty(self):
        class AnswerLLMClient:
            def generate_grounded_answer(self, question, retrieved, graph_context):
                return {
                    "answer": "",
                    "fromKnowledgeBase": "The uploaded material says TCP needs three handshakes to confirm both directions.",
                    "modelSupplement": "",
                    "citations": [{"source": retrieved[0]["source"], "chunkIndex": retrieved[0]["chunkIndex"]}],
                    "relatedGraphNodes": [],
                    "engine": "llm_with_kb",
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "network.md",
                                "text": "TCP needs three handshakes to confirm both directions.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )
        with patch("knowbook_api.views.get_llm_client", return_value=AnswerLLMClient()):
            response = self.client.post(
                "/api/ask",
                data=json.dumps({"question": "Why does TCP need three handshakes?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            payload["answer"]["answer"],
            "The uploaded material says TCP needs three handshakes to confirm both directions.",
        )
        self.assertIn("The uploaded material says TCP needs three handshakes", payload["answer"]["answerMd"])

    def test_ingest_endpoint_returns_summary_markdown(self):
        class FakeLLMClient:
            def generate_knowledge_enrichment(self, kb):
                return {
                    "summary": {
                        "title": "Prefix Sum Study Guide",
                        "overview": "Prefix sums turn repeated range sums into constant-time lookups.",
                        "keyPoints": ["Build a cumulative array once", "Use subtraction for range sums"],
                        "studyAdvice": ["Practice 1D before 2D variants"],
                    },
                    "keywordIndex": [],
                    "qaPairs": [],
                    "graph": {
                        "nodes": [
                            {
                                "id": "node-prefix",
                                "name": "Prefix Sum",
                                "type": "core",
                                "level": 1,
                                "summary": "Range-sum building block",
                                "keywords": ["prefix"],
                                "sourceChunkIds": [kb["chunks"][0]["id"]],
                                "importance": 1,
                            }
                        ],
                        "links": [],
                    },
                }

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=FakeLLMClient()
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "algo.md",
                                "text": "Prefix sums answer range-sum queries quickly.",
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("# Prefix Sum Study Guide", payload["summaryMd"])
        self.assertIn("## Key Points", payload["summaryMd"])
        self.assertIn("- Build a cumulative array once", payload["summaryMd"])

    def test_build_summary_markdown_keeps_embedded_markdown_as_blocks(self):
        from knowbook_api.serializers import build_summary_markdown

        summary_md = build_summary_markdown(
            {
                "title": "本地知识库摘要",
                "overview": "前缀和有多种扩展。",
                "keyPoints": [
                    "以下是前缀和最核心的几种变种： ### 1. 二维/多维前缀和\n- 核心逻辑：基于容斥原理。\n- 适用场景：矩形区域求和。"
                ],
                "studyAdvice": ["先读核心概念，再结合问答和练习检查理解。"],
            }
        )

        self.assertNotIn("- 以下是前缀和最核心的几种变种： ### 1.", summary_md)
        self.assertIn("### 1. 二维/多维前缀和", summary_md)
        self.assertIn("\n- 核心逻辑：基于容斥原理。", summary_md)


    def test_ingest_auto_detects_algorithm_problem_solution_graph(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "rmq.md",
                                "text": (
                                    "二维 RMQ 问题和静态区间极速查询可以通过 ST表、二维前缀和和线段树来比较。"
                                    "ST表适合静态查询，二维前缀和适合矩形区域求和，线段树更适合高频更新。"
                                ),
                            }
                        ],
                        "graphMode": "auto",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["mode"], "algorithm_problem_solution")
        self.assertIn("solves", graph["allowedRelationTypes"])
        self.assertIn("alternative", graph["allowedRelationTypes"])
        node_names = {node["name"] for node in graph["nodes"]}
        self.assertIn("ST表", node_names)
        self.assertIn("二维前缀和", node_names)
        self.assertTrue(any(link["type"] == "alternative" for link in graph["links"]))

    def test_ingest_graph_mode_override_forces_systems_template(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "fullstack.md",
                                "text": "Next.js Server Component fetches data with Prisma and is styled by Tailwind CSS.",
                            }
                        ],
                        "graphMode": "systems_layered",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["mode"], "systems_layered")
        self.assertEqual(graph["detection"]["strategy"], "manual_override")
        self.assertIn("implements", graph["allowedRelationTypes"])

    def test_ingest_systems_mode_builds_pointer_virtual_memory_mmu_path(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "csapp.md",
                                "text": (
                                    "C 语言指针会映射到虚拟内存地址。缺页异常由操作系统内核处理，"
                                    "而 MMU 负责地址翻译和页表访问。"
                                ),
                            }
                        ],
                        "graphMode": "auto",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["mode"], "systems_layered")
        node_names = {node["name"] for node in graph["nodes"]}
        self.assertIn("C语言指针", node_names)
        self.assertIn("虚拟内存", node_names)
        self.assertIn("MMU", node_names)
        self.assertTrue(any(link["type"] in {"maps_to", "implements", "triggers"} for link in graph["links"]))

    def test_ingest_fullstack_mode_builds_component_dependency_graph(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "stack.md",
                                "text": (
                                    "A Next.js Server Component fetches data with Prisma. "
                                    "The page is styled by Tailwind CSS and can call a Route Handler API."
                                ),
                            }
                        ],
                        "graphMode": "auto",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["mode"], "fullstack_component_dependency")
        node_names = {node["name"] for node in graph["nodes"]}
        self.assertIn("Server Component", node_names)
        self.assertIn("Prisma", node_names)
        self.assertIn("Tailwind CSS", node_names)
        self.assertTrue(any(link["type"] == "fetches_data_with" for link in graph["links"]))
        self.assertTrue(any(link["type"] == "styled_by" for link in graph["links"]))

    def test_normalize_graph_downgrades_invalid_types_to_template_whitelist(self):
        from knowbook_api.services import normalize_graph

        kb = {"chunks": [{"id": "chunk-1", "text": "二维 RMQ uses ST table."}]}
        normalized = normalize_graph(
            {
                "mode": "algorithm_problem_solution",
                "nodes": [
                    {"id": "n1", "name": "二维 RMQ 问题", "type": "bad_type", "sourceChunkIds": ["chunk-1"]},
                    {"id": "n2", "name": "ST表", "type": "solution", "sourceChunkIds": ["chunk-1"]},
                ],
                "links": [{"id": "e1", "source": "n1", "target": "n2", "type": "unknown_relation"}],
            },
            kb,
            {"mode": "algorithm_problem_solution", "nodes": [], "links": []},
        )

        self.assertIn(normalized["nodes"][0]["type"], normalized["allowedNodeTypes"])
        self.assertIn(normalized["links"][0]["type"], normalized["allowedRelationTypes"])
        self.assertEqual(normalized["links"][0]["type"], "solves")


    def test_ingest_returns_learning_route_metadata_for_algorithm_mode(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "rmq.md",
                                "text": (
                                    "二维 RMQ 问题、静态区间查询、ST表、二维前缀和、线段树高频更新。"
                                    "ST表和二维前缀和适合静态查询，线段树适合高频更新。"
                                ),
                            }
                        ],
                        "graphMode": "algorithm_problem_solution",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["contextStrategy"], "full_batch_route_summarization")
        self.assertTrue(graph["learningRoute"])
        self.assertTrue(graph["startNodes"])
        self.assertIn("branchGroups", graph)
        self.assertIn("progressionSummary", graph)
        self.assertIn("roadmap", graph)
        self.assertTrue(graph["roadmap"]["sourceNodeId"])
        self.assertTrue(graph["roadmap"]["nodes"])
        self.assertTrue(all(not isinstance(item.get("nextNodeId"), list) for item in graph["roadmap"]["nodes"]))
        first_step = graph["learningRoute"][0]
        self.assertIn("whyLearnNow", first_step)
        self.assertIn("extendsTo", first_step)
        self.assertIn("branchOptions", first_step)

    def test_ingest_defaults_to_chapter_learning_route_with_structured_nodes_and_links(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "csapp-ch1.md",
                                "text": (
                                    "# 第一章 信息的表示与处理\n"
                                    "## 1.1 信息存储\n"
                                    "补码、位向量和字节序是核心概念。O(1) 是常见复杂度结论。\n"
                                    "## 1.2 常考对比\n"
                                    "高频考法：区分大端与小端，不要混淆补码和原码。\n"
                                    "公式：x = B2U(X)。算法：位扩展。\n"
                                ),
                            }
                        ]
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertEqual(graph["mode"], "chapter_learning_route")
        self.assertIn("chapter", graph["allowedNodeTypes"])
        self.assertIn("exam_point", graph["allowedNodeTypes"])
        self.assertIn("formula_or_algorithm", graph["allowedNodeTypes"])
        self.assertEqual(
            set(graph["allowedRelationTypes"]),
            {"prerequisite_of", "belongs_to", "related_to", "easy_to_confuse_with"},
        )
        node_types = {node["type"] for node in graph["nodes"]}
        self.assertIn("chapter", node_types)
        self.assertIn("concept", node_types)
        self.assertIn("exam_point", node_types)
        self.assertIn("formula_or_algorithm", node_types)
        self.assertTrue(all(node["sourceChunkIds"] for node in graph["nodes"] if node["type"] != "external_prerequisite"))
        link_types = {link["type"] for link in graph["links"]}
        self.assertIn("belongs_to", link_types)
        self.assertIn("related_to", link_types)
        self.assertIn("easy_to_confuse_with", link_types)
        self.assertEqual(graph["metadata"]["chapterSource"], "document_headings_first")
        self.assertTrue(graph["metadata"]["externalPrerequisitesEnabled"])

    def test_ingest_chapter_learning_route_marks_external_prerequisites(self):
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=None
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "rmq-chapter.md",
                                "text": (
                                    "# RMQ 专题\n"
                                    "二维前缀和可以解决静态矩形求和，但要先理解一维前缀和。\n"
                                    "高频考法：区分二维前缀和与线段树的适用场景。\n"
                                ),
                            }
                        ],
                        "graphMode": "chapter_learning_route",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        external_nodes = [node for node in graph["nodes"] if node["type"] == "external_prerequisite"]
        self.assertTrue(external_nodes)
        self.assertTrue(all(node["metadata"].get("external") for node in external_nodes))
        prerequisite_links = [link for link in graph["links"] if link["type"] == "prerequisite_of"]
        self.assertTrue(prerequisite_links)
        first_link = prerequisite_links[0]
        target_roadmap = next(item for item in graph["roadmap"]["nodes"] if item["nodeId"] == first_link["target"])
        self.assertIn(first_link["source"], target_roadmap["prerequisiteNodeIds"])
        self.assertIn(first_link["source"], target_roadmap["directPrerequisiteNodeIds"])

    def test_graph_explain_returns_roadmap_prerequisites_and_next_node(self):
        class EmptyLLMClient:
            def generate_knowledge_enrichment(self, kb, graph_mode=None, graph_template=None):
                return {}

            def explain_graph_node(self, node, neighbors, chunks, path_context=None):
                return {}

        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=EmptyLLMClient()
        ):
            ingest = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [
                            {
                                "name": "rmq-chapter.md",
                                "text": (
                                    "# RMQ 专题\n"
                                    "二维前缀和可以解决静态矩形求和，但要先理解一维前缀和。\n"
                                    "高频考法：区分二维前缀和与线段树的适用场景。\n"
                                ),
                            }
                        ],
                        "graphMode": "chapter_learning_route",
                    }
                ),
                content_type="application/json",
            )
            graph = ingest.json()["graph"]
            prerequisite_link = next(link for link in graph["links"] if link["type"] == "prerequisite_of")
            source_response = self.client.post(
                "/api/graph/explain",
                data=json.dumps({"nodeId": prerequisite_link["source"]}),
                content_type="application/json",
            )
            target_response = self.client.post(
                "/api/graph/explain",
                data=json.dumps({"nodeId": prerequisite_link["target"]}),
                content_type="application/json",
            )

        self.assertEqual(source_response.status_code, 200)
        self.assertEqual(target_response.status_code, 200)
        source_payload = source_response.json()
        target_payload = target_response.json()
        self.assertIn("prerequisiteNodes", target_payload)
        self.assertIn("directPrerequisiteNodes", target_payload)
        self.assertIn("recommendedNextNode", source_payload)
        self.assertTrue(any(node["id"] == prerequisite_link["source"] for node in target_payload["prerequisiteNodes"]))
        self.assertTrue(source_payload["recommendedNextNode"])
        self.assertIsInstance(source_payload["recommendedNextNode"], dict)

    def test_ingest_batches_full_chunk_set_for_route_summary(self):
        class RouteSummaryLLMClient:
            def __init__(self):
                self.batch_calls = []

            def summarize_graph_context_batches(self, kb, graph_mode=None, graph_template=None):
                self.batch_calls.append(len(kb["chunks"]))
                return {
                    "contextCoverage": {"chunksRead": len(kb["chunks"]), "totalChunks": len(kb["chunks"]), "coverageRatio": 1.0},
                    "contextBatches": 3,
                    "routeNotes": [{"batch": 1}, {"batch": 2}, {"batch": 3}],
                    "contextStrategy": "full_batch_route_summarization",
                }

            def generate_knowledge_enrichment_from_route_summary(self, kb, route_summary, graph_mode=None, graph_template=None):
                return {
                    "summary": {"title": "Long doc route"},
                    "keywordIndex": [],
                    "qaPairs": [],
                    "graph": {
                        "mode": graph_mode,
                        "nodes": [
                            {"id": "node-start", "name": "起点知识", "type": "scenario", "sourceChunkIds": [kb["chunks"][0]["id"]]},
                            {"id": "node-next", "name": "下一步知识", "type": "thinking_model", "sourceChunkIds": [kb["chunks"][-1]["id"]]},
                        ],
                        "links": [{"source": "node-start", "target": "node-next", "type": "applies_to"}],
                        "learningRoute": [
                            {
                                "id": "route-1",
                                "title": "起点知识",
                                "nodeId": "node-start",
                                "stage": 1,
                                "whyLearnNow": "先学基础场景。",
                                "learnAfter": [],
                                "extendsTo": ["下一步知识"],
                                "branchOptions": [],
                                "recommendedQuestions": ["为什么从这里开始？"],
                            }
                        ],
                    },
                }

        long_text = " ".join([f"Chunk {index} explains RMQ and static queries." for index in range(1, 40)])
        fake = RouteSummaryLLMClient()
        with patch("knowbook_api.views.get_ragflow_client", return_value=None), patch(
            "knowbook_api.views.get_llm_client", return_value=fake
        ):
            response = self.client.post(
                "/api/ingest",
                data=json.dumps(
                    {
                        "documents": [{"name": "long.md", "text": long_text}],
                        "chunkSize": 180,
                        "overlap": 20,
                        "graphMode": "algorithm_problem_solution",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        graph = response.json()["graph"]
        self.assertGreater(fake.batch_calls[0], 12)
        self.assertEqual(graph["contextStrategy"], "full_batch_route_summarization")
        self.assertEqual(graph["contextCoverage"]["chunksRead"], graph["contextCoverage"]["totalChunks"])
        self.assertEqual(graph["contextBatches"], 3)


if __name__ == "__main__":
    unittest.main()
