import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from models import TranscriptSegment
from prompt_builder import build_text_messages


class PromptBuilderKnowledgeTests(unittest.TestCase):
    def test_prompt_contains_required_knowledge_structure(self):
        segments = [
            TranscriptSegment(start=0, end=2, text="第一段"),
            TranscriptSegment(start=2, end=5, text="第二段"),
        ]

        messages = build_text_messages(
            video_title="测试课程",
            segments=segments,
            tags=["python"],
            output_format=["summary", "link"],
            style="detailed",
            extras=None,
        )

        content = messages[0]["content"]
        required = [
            "## 核心概念",
            "## 方法与步骤",
            "## 常见误区/注意事项",
            "## 实操要点",
            "## 术语与速查",
            "## AI 总结",
        ]
        for item in required:
            self.assertIn(item, content)

        self.assertIn("不是按讲解时间顺序复述", content)


if __name__ == "__main__":
    unittest.main()
