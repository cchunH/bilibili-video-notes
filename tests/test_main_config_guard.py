import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main
from scripts.config import AppConfig


class MainConfigGuardTests(unittest.TestCase):
    def test_to_env_path_from_wsl_mount(self):
        self.assertEqual(main._to_env_path("/mnt/d/Notes/courses"), "D:/Notes/courses")

    def test_upsert_env_updates_and_appends(self):
        with tempfile.TemporaryDirectory() as td:
            env_file = Path(td) / ".env"
            env_file.write_text("A=1\n# keep\nB=2\n", encoding="utf-8")
            main._upsert_env(env_file, {"B": "22", "C": "3"})
            text = env_file.read_text(encoding="utf-8")
            self.assertIn("A=1", text)
            self.assertIn("B=22", text)
            self.assertIn("C=3", text)
            self.assertIn("# keep", text)

    def test_required_missing_items_for_glm(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "glm"}, clear=True):
            app = AppConfig.from_sources()
            missing = main._required_missing_items(app)
            self.assertEqual(missing[0][0], "GLM_API_KEY")

    def test_required_missing_items_for_ollama(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
            app = AppConfig.from_sources()
            missing = main._required_missing_items(app)
            self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
