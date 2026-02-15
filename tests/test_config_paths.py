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


if __name__ == "__main__":
    unittest.main()
