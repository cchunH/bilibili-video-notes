import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from note_helper import replace_content_markers, generate_jump_url, extract_screenshot_markers


class NoteHelperLinkTests(unittest.TestCase):
    def test_replace_content_markers_removes_stars(self):
        text = "## 标题 *Content-[01:23]*"
        out = replace_content_markers(text, "BV1abc")
        self.assertNotIn("Content", out)
        self.assertIn("?t=83", out)

    def test_bilibili_url_with_multi_p(self):
        url = generate_jump_url("BV12auGzHEcy_p6", "bilibili", 90)
        self.assertIn("?p=6&t=90", url)

    def test_bilibili_url_without_query(self):
        url = generate_jump_url("BV1c6rZBiEDv", "bilibili", 30)
        self.assertTrue(url.endswith("?t=30"))

    def test_extract_screenshot_markers_with_outer_brackets(self):
        text = "示例 [*Screenshot-[01:23]*] 以及 *Screenshot-[02:34]*"
        markers = extract_screenshot_markers(text)
        timestamps = [ts for _, ts in markers]
        self.assertIn(83, timestamps)
        self.assertIn(154, timestamps)


if __name__ == "__main__":
    unittest.main()
