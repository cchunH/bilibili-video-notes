import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from note_generator import NoteGenerator, NoteGeneratorConfig


class CleanupPolicyTests(unittest.TestCase):
    @patch("note_generator.get_transcriber")
    @patch("note_generator.BilibiliDownloader")
    def test_cleanup_always_removes_temp_files(self, _mock_downloader, _mock_transcriber):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            audio = root / "audio.mp3"
            video = root / "video.mp4"
            audio.write_bytes(b"a")
            video.write_bytes(b"v")

            cfg = NoteGeneratorConfig(
                output_dir=str(root / "notes"),
                cache_dir=str(root / "cache"),
                cleanup_policy="always",
            )
            generator = NoteGenerator(cfg)
            generator.audio_path = str(audio)
            generator.video_path = str(video)

            generator.cleanup("task001")
            self.assertFalse(audio.exists())
            self.assertFalse(video.exists())

    @patch("note_generator.get_transcriber")
    @patch("note_generator.BilibiliDownloader")
    def test_cleanup_non_always_keeps_files(self, _mock_downloader, _mock_transcriber):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            audio = root / "audio.mp3"
            audio.write_bytes(b"a")

            cfg = NoteGeneratorConfig(
                output_dir=str(root / "notes"),
                cache_dir=str(root / "cache"),
                cleanup_policy="manual",
            )
            generator = NoteGenerator(cfg)
            generator.audio_path = str(audio)

            generator.cleanup("task002")
            self.assertTrue(audio.exists())


if __name__ == "__main__":
    unittest.main()
