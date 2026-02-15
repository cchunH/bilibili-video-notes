import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from llm_router import LLMRouter, LLMRouterConfig
from models import TranscriptSegment


class DummyProvider:
    def __init__(self):
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        return "ok"


class LLMRouterTests(unittest.TestCase):
    def setUp(self):
        self.segments = [TranscriptSegment(start=0, end=3, text="测试内容")]

    @patch("llm_router.get_llm_provider")
    def test_text_route_uses_text_model_and_plain_content(self, mock_get_provider):
        provider = DummyProvider()
        captured_models = []

        def _factory(*args, **kwargs):
            captured_models.append(kwargs["config"].model_name)
            return provider

        mock_get_provider.side_effect = _factory

        router = LLMRouter(
            LLMRouterConfig(
                provider="glm",
                api_key="k",
                base_url="https://example.com/v1",
                text_model="glm-4.7-flash",
                vision_model="glm-4.6v-flashx",
            )
        )

        out = router.summarize_text(
            video_title="标题",
            segments=self.segments,
            tags=["tag"],
            output_format=["summary"],
            style="detailed",
            extras=None,
        )

        self.assertEqual(out, "ok")
        self.assertEqual(captured_models[-1], "glm-4.7-flash")
        messages = provider.calls[-1][0]
        self.assertIsInstance(messages[0]["content"], str)

    @patch("llm_router.get_llm_provider")
    def test_vision_route_uses_vision_model_and_array_content(self, mock_get_provider):
        provider = DummyProvider()
        captured_models = []

        def _factory(*args, **kwargs):
            captured_models.append(kwargs["config"].model_name)
            return provider

        mock_get_provider.side_effect = _factory

        router = LLMRouter(
            LLMRouterConfig(
                provider="glm",
                api_key="k",
                base_url="https://example.com/v1",
                text_model="glm-4.7-flash",
                vision_model="glm-4.6v-flashx",
            )
        )

        out = router.summarize_with_vision(
            video_title="标题",
            segments=self.segments,
            tags=["tag"],
            output_format=["summary", "screenshot"],
            style="detailed",
            extras=None,
            image_urls=["data:image/jpeg;base64,AAA"],
        )

        self.assertEqual(out, "ok")
        self.assertEqual(captured_models[-1], "glm-4.6v-flashx")
        content = provider.calls[-1][0][0]["content"]
        self.assertIsInstance(content, list)
        self.assertTrue(any(item.get("type") == "image_url" for item in content if isinstance(item, dict)))

    @patch("llm_router.get_llm_provider")
    def test_thinking_payload_for_glm(self, mock_get_provider):
        provider = DummyProvider()
        mock_get_provider.return_value = provider

        router = LLMRouter(
            LLMRouterConfig(
                provider="glm",
                api_key="k",
                base_url="https://example.com/v1",
                text_model="glm-4.7-flash",
                vision_model="glm-4.6v-flashx",
                enable_thinking=True,
            )
        )

        router.summarize_text(
            video_title="标题",
            segments=self.segments,
            tags=[],
            output_format=["summary"],
            style="detailed",
            extras=None,
        )

        kwargs = provider.calls[-1][1]
        self.assertEqual(kwargs.get("extra_body"), {"thinking": {"type": "enabled"}})


if __name__ == "__main__":
    unittest.main()
