import json
import os
import sys
import unittest
from pathlib import Path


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
        response = self.client.post(
            "/api/ingest",
            data=json.dumps(
                {
                    "documents": [
                        {
                            "name": "network.md",
                            "text": "RAGFlow 抽取知识图谱。TCP 三次握手确认双方收发能力。DeepTutor 标记薄弱节点。",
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

    def test_ask_endpoint_returns_answer_path_and_three_exercises(self):
        self.client.post(
            "/api/ingest",
            data=json.dumps(
                {
                    "documents": [
                        {
                            "name": "network.md",
                            "text": "TCP 三次握手用于确认双方收发能力。RAG 回答需要引用来源。",
                        }
                    ]
                }
            ),
            content_type="application/json",
        )

        response = self.client.post(
            "/api/ask",
            data=json.dumps({"question": "TCP 三次握手为什么重要？"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("answer", payload["answer"])
        self.assertIn("graphPath", payload)
        self.assertEqual(len(payload["exercises"]), 3)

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


if __name__ == "__main__":
    unittest.main()
