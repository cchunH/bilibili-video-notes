import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import config as cfg


class ConfigPathTests(unittest.TestCase):
    def test_windows_path_converted_on_posix(self):
        with patch.object(cfg.os, "name", "posix"):
            path = cfg._normalize_path("D:/Notes")
            self.assertEqual(str(path), "/mnt/d/Notes")

    def test_windows_path_kept_on_windows(self):
        with patch.object(cfg.os, "name", "nt"):
            path = cfg._normalize_path("D:/Notes")
            normalized = str(path).replace("\\", "/")
            self.assertEqual(normalized, "D:/Notes")

    def test_additional_path_settings_from_env(self):
        with patch.dict(
            cfg.os.environ,
            {
                "ASSETS_DIR_NAME": "attachments",
                "NOTE_SUBDIR": "courses/bilibili",
            },
            clear=False,
        ):
            app = cfg.AppConfig.from_sources()
            self.assertEqual(app.paths.assets_dir_name, "attachments")
            self.assertEqual(app.paths.note_subdir, "courses/bilibili")

    def test_rel_setting_normalization(self):
        with patch.dict(
            cfg.os.environ,
            {
                "ASSETS_DIR_NAME": "\\assets\\images\\",
                "NOTE_SUBDIR": "../notes\\weekly/",
            },
            clear=False,
        ):
            app = cfg.AppConfig.from_sources()
            self.assertEqual(app.paths.assets_dir_name, "assets/images")
            self.assertEqual(app.paths.note_subdir, "notes/weekly")

    def test_default_output_prefers_d_notes_if_exists(self):
        with patch.object(cfg.os, "name", "nt"), \
             patch.dict(cfg.os.environ, {"CACHE_DIR": "D:/Cache"}, clear=True), \
             patch("config.Path.exists", return_value=True):
            app = cfg.AppConfig.from_sources()
            normalized = str(app.paths.output_dir).replace("\\", "/")
            self.assertEqual(normalized, "D:/Notes")


if __name__ == "__main__":
    unittest.main()
