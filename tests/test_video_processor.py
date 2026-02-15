import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import video_processor as vp


class VideoProcessorTests(unittest.TestCase):
    def test_generate_screenshot_handles_non_utf8_stderr(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            video = root / "a.mp4"
            video.write_bytes(b"dummy")

            with patch.object(vp, "resolve_ffmpeg", return_value="ffmpeg"):
                with patch.object(
                    vp.subprocess,
                    "run",
                    return_value=SimpleNamespace(returncode=1, stderr=b"\xff\xfe\xaa"),
                ):
                    with self.assertRaises(vp.ScreenshotError) as ctx:
                        vp.generate_screenshot(str(video), str(root), 1, 0)
                    self.assertIn("ffmpeg 截图失败", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
