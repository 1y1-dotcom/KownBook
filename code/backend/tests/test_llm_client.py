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
        return FakeResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": "这是大模型基于课程片段生成的解释。"
                        }
                    }
                ]
            }
        )


class LLMClientTests(unittest.TestCase):
    def test_from_env_accepts_openai_compatible_settings(self):
        from knowbook_api.llm_client import LLMClient

        self.assertIsNone(LLMClient.from_env({}))
        client = LLMClient.from_env(
            {
                "LLM_BASE_URL": "http://llm.local/v1",
                "LLM_API_KEY": "key",
                "LLM_MODEL": "demo-model",
            },
            session=FakeSession(),
        )

        self.assertIsNotNone(client)

    def test_generate_answer_uses_openai_compatible_chat_completions(self):
        from knowbook_api.llm_client import LLMClient

        session = FakeSession()
        client = LLMClient("http://llm.local/v1", "secret", "demo-model", session=session)
        answer = client.generate_answer(
            "为什么 TCP 需要三次握手？",
            [
                {
                    "source": "network.md",
                    "page": 1,
                    "chunkIndex": 1,
                    "text": "TCP 三次握手用于确认双方收发能力并同步初始序列号。",
                }
            ],
        )

        self.assertEqual(answer, "这是大模型基于课程片段生成的解释。")
        call = session.calls[0]
        self.assertEqual(call[1], "http://llm.local/v1/chat/completions")
        self.assertEqual(call[2]["headers"]["Authorization"], "Bearer secret")
        self.assertEqual(call[2]["json"]["model"], "demo-model")
        messages = call[2]["json"]["messages"]
        self.assertIn("provided course material", messages[0]["content"])
        self.assertIn("TCP 三次握手", messages[1]["content"])

    def test_parse_json_content_accepts_plain_and_fenced_json(self):
        from knowbook_api.llm_client import LLMClient

        self.assertEqual(LLMClient.parse_json_content('{"ok": true}')["ok"], True)
        fenced = "```json\n{\"items\": [\"TCP\", \"RAG\"]}\n```"

        self.assertEqual(LLMClient.parse_json_content(fenced)["items"], ["TCP", "RAG"])

    def test_parse_json_content_uses_fallback_for_invalid_json(self):
        from knowbook_api.llm_client import LLMClient

        fallback = {"ok": False, "items": []}

        self.assertEqual(LLMClient.parse_json_content("not json", fallback=fallback), fallback)


if __name__ == "__main__":
    unittest.main()
