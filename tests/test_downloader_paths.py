import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bilibili_downloader as bd


class DownloaderPathTests(unittest.TestCase):
    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_detect_multi_p_video_file(self):
        downloader = bd.BilibiliDownloader(bd.DownloadConfig())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            f1 = out / "BV12auGzHEcy_p6.mp4"
            f2 = out / "BV12auGzHEcy.mp4"
            f1.write_bytes(b"video1")
            f2.write_bytes(b"video2")

            found = downloader._find_existing_video_file(
                out,
                downloader._candidate_video_stems(video_id="BV12auGzHEcy", playlist_index=6),
            )
            self.assertIsNotNone(found)
            self.assertIn("BV12auGzHEcy", found.name)

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_extract_playlist_index(self):
        downloader = bd.BilibiliDownloader(bd.DownloadConfig())
        url = "https://www.bilibili.com/video/BV12auGzHEcy/?p=6&spm_id_from=333.788"
        self.assertEqual(downloader._extract_playlist_index(url), 6)

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_detect_downloaded_video_path_from_requested_downloads(self):
        downloader = bd.BilibiliDownloader(bd.DownloadConfig())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            actual = out / "BV1c6rZBiEDv.mp4"
            actual.write_bytes(b"x")
            info = {"id": "BV1c6rZBiEDv", "requested_downloads": [{"filepath": str(actual)}]}

            detected = downloader._detect_downloaded_video_path(
                info=info,
                output_dir=out,
                video_id="BV1c6rZBiEDv",
                playlist_index=None,
            )
            self.assertEqual(detected, actual)


if __name__ == "__main__":
    unittest.main()
