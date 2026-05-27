import os
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))


class EnvLoaderTests(unittest.TestCase):
    def test_load_env_file_reads_ragflow_and_llm_settings(self):
        from knowbook_api.env_loader import load_env_file

        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "\n".join(
                    [
                        "RAGFLOW_BASE_URL=http://127.0.0.1:9380",
                        "RAGFLOW_API_KEY=ragflow-key",
                        "RAGFLOW_DATASET_ID=dataset-1",
                        "RAGFLOW_CHAT_ID=chat-1",
                        "LLM_BASE_URL=https://api.openai.com/v1",
                        "LLM_API_KEY=llm-key",
                        "LLM_MODEL=gpt-4o-mini",
                    ]
                ),
                encoding="utf-8",
            )
            environ = {}

            loaded = load_env_file(env_path=env_path, environ=environ)

        self.assertEqual(loaded["RAGFLOW_BASE_URL"], "http://127.0.0.1:9380")
        self.assertEqual(loaded["RAGFLOW_API_KEY"], "ragflow-key")
        self.assertEqual(loaded["LLM_MODEL"], "gpt-4o-mini")
        self.assertEqual(environ["RAGFLOW_CHAT_ID"], "chat-1")
        self.assertEqual(environ["LLM_API_KEY"], "llm-key")

    def test_load_env_file_preserves_existing_environment_values(self):
        from knowbook_api.env_loader import load_env_file

        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("RAGFLOW_API_KEY=file-key\n", encoding="utf-8")
            environ = {"RAGFLOW_API_KEY": "shell-key"}

            loaded = load_env_file(env_path=env_path, environ=environ)

        self.assertEqual(loaded["RAGFLOW_API_KEY"], "shell-key")
        self.assertEqual(environ["RAGFLOW_API_KEY"], "shell-key")

    def test_load_env_file_ignores_comments_blank_lines_and_missing_files(self):
        from knowbook_api.env_loader import load_env_file

        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "\n".join(
                    [
                        "# comment",
                        "",
                        "OPENAI_MODEL=gpt-4.1-mini",
                        "INVALID_LINE",
                        "OPENAI_API_KEY=demo-key",
                    ]
                ),
                encoding="utf-8",
            )
            environ = {}

            loaded = load_env_file(env_path=env_path, environ=environ)
            missing = load_env_file(env_path=Path(temp_dir) / ".missing", environ={})

        self.assertEqual(loaded["OPENAI_MODEL"], "gpt-4.1-mini")
        self.assertEqual(loaded["OPENAI_API_KEY"], "demo-key")
        self.assertNotIn("INVALID_LINE", loaded)
        self.assertEqual(missing, {})


if __name__ == "__main__":
    unittest.main()
