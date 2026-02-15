import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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

    def test_bootstrap_env_file_create_from_example(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            env_path = base / ".env"
            example_path = base / ".env.example"
            example_path.write_text("A=1\nB=2\n", encoding="utf-8")

            main._bootstrap_env_file(env_path, example_path)
            self.assertTrue(env_path.exists())
            self.assertEqual(env_path.read_text(encoding="utf-8"), "A=1\nB=2\n")

    def test_bootstrap_env_file_backfill_missing_keys(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            env_path = base / ".env"
            example_path = base / ".env.example"
            env_path.write_text("OUTPUT_DIR=D:/Notes\nNOTE_SUBDIR=bilibili\nASSETS_DIR_NAME=assets\n", encoding="utf-8")
            example_path.write_text("OUTPUT_DIR=notes\nNOTE_SUBDIR=\nASSETS_DIR_NAME=assets\nGLM_API_KEY=your_key\n", encoding="utf-8")

            main._bootstrap_env_file(env_path, example_path)
            text = env_path.read_text(encoding="utf-8")
            self.assertIn("OUTPUT_DIR=D:/Notes", text)
            self.assertIn("GLM_API_KEY=your_key", text)
            self.assertIn("Auto-added missing keys", text)

    def _build_args(self, **kwargs):
        base = {
            "video_url": "https://www.bilibili.com/video/BV1",
            "platform": "bilibili",
            "format": ["summary"],
            "output": None,
            "cache": None,
            "cookies": None,
            "assets_dir_name": None,
            "note_subdir": None,
            "provider": None,
            "api_base": None,
            "api_key": None,
            "text_model": None,
            "model": None,
            "vision_model": None,
            "yes": False,
            "confirm_level": "soft",
        }
        base.update(kwargs)
        return SimpleNamespace(**base)

    def test_soft_confirm_no_change_auto_continue(self):
        args = self._build_args(confirm_level="soft")
        with patch("main._is_interactive", return_value=False):
            ok = main._confirm_before_run(args, AppConfig.from_sources(), env_updates={})
        self.assertTrue(ok)

    def test_soft_confirm_with_cli_override_requires_interactive(self):
        args = self._build_args(confirm_level="soft", output="D:/Notes")
        with patch("main._is_interactive", return_value=False):
            ok = main._confirm_before_run(args, AppConfig.from_sources(), env_updates={})
        self.assertFalse(ok)

    def test_off_confirm_always_continue(self):
        args = self._build_args(confirm_level="off")
        with patch("main._is_interactive", return_value=False):
            ok = main._confirm_before_run(args, AppConfig.from_sources(), env_updates={})
        self.assertTrue(ok)

    def test_ensure_persistent_config_raises_friendly_error_non_interactive(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base / ".env.example").write_text(
                "LLM_PROVIDER=glm\nGLM_API_KEY=your_glm_api_key_here\nOUTPUT_DIR=notes\nCACHE_DIR=cache\nCOOKIES_FILE=cookies.txt\n",
                encoding="utf-8",
            )
            prev = Path.cwd()
            try:
                os.chdir(base)
                with patch.dict(os.environ, {"LLM_PROVIDER": "glm"}, clear=True), \
                     patch("main._is_interactive", return_value=False):
                    app = AppConfig.from_sources()
                    args = self._build_args(confirm_level="strict")
                    with self.assertRaises(main.ConfigWorkflowError):
                        main._ensure_persistent_config(args, app)
            finally:
                os.chdir(prev)


if __name__ == "__main__":
    unittest.main()
