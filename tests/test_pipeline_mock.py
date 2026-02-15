import json
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from models import AudioMeta, TranscriptResult, TranscriptSegment
from note_generator import NoteGenerator, NoteGeneratorConfig


class DummyTranscriber:
    def transcript(self, _):
        return TranscriptResult(
            language="zh",
            full_text="fallback text",
            segments=[TranscriptSegment(start=0, end=2, text="fallback")],
        )


class DummyLLMRouter:
    def __init__(self, text_response="## 核心概念\n内容\n## 方法与步骤\n内容\n## 常见误区/注意事项\n内容\n## 实操要点\n内容\n## 术语与速查\n内容\n## AI 总结\n内容"):
        self.text_response = text_response

    def summarize_text(self, **kwargs):
        return self.text_response

    def summarize_with_vision(self, **kwargs):
        return self.text_response


class MockPipelineTests(unittest.TestCase):
    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_mock_pipeline_success(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV1.mp3"
            video_file = cache / "BV1.mp4"
            audio_file.write_bytes(b"audio")
            video_file.write_bytes(b"video")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV1x",
                        title="测试课程",
                        duration=120,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": ["python"]},
                    )

                def download_video(self, *_):
                    return str(video_file)

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="知识点A 知识点B",
                        segments=[TranscriptSegment(start=0, end=10, text="知识点A")],
                    )

            cfg = NoteGeneratorConfig(output_dir=str(notes), cache_dir=str(cache), cleanup_policy="always")

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=DummyLLMRouter()):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV1x",
                    output_format=["summary"],
                    task_id="taskok01",
                )

            self.assertIn("## AI 总结", result.markdown)
            output_files = list(notes.glob("*.md"))
            self.assertTrue(output_files)
            self.assertFalse(audio_file.exists())
            # summary-only 流程不会触发视频下载与清理
            self.assertTrue(video_file.exists())

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_screenshot_failure_auto_downgrade(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV2.mp3"
            audio_file.write_bytes(b"audio")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV2x",
                        title="截图降级课程",
                        duration=60,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    raise RuntimeError("video failed")

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="文本仍可生成",
                        segments=[TranscriptSegment(start=0, end=8, text="文本仍可生成")],
                    )

            cfg = NoteGeneratorConfig(output_dir=str(notes), cache_dir=str(cache), cleanup_policy="always")

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=DummyLLMRouter()):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV2x?p=6",
                    output_format=["summary", "screenshot"],
                    task_id="taskok02",
                )

            self.assertIn("## 核心概念", result.markdown)
            self.assertFalse(audio_file.exists())

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_attachment_path_strategy(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV4.mp3"
            video_file = cache / "BV4.mp4"
            audio_file.write_bytes(b"audio")
            video_file.write_bytes(b"video")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV4x",
                        title="rag基本流程",
                        duration=90,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    return str(video_file)

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="截图测试",
                        segments=[TranscriptSegment(start=5, end=10, text="截图测试")],
                    )

            class ScreenshotLLMRouter(DummyLLMRouter):
                def __init__(self):
                    super().__init__(
                        text_response=(
                            "## 核心概念\\n内容\\n"
                            "## 方法与步骤\\n内容 *Screenshot-[00:05]*\\n"
                            "## 常见误区/注意事项\\n内容\\n"
                            "## 实操要点\\n内容\\n"
                            "## 术语与速查\\n内容\\n"
                            "## AI 总结\\n内容"
                        )
                    )

            def fake_generate_screenshot(video_path, output_dir, timestamp, index, **kwargs):
                out = Path(output_dir)
                out.mkdir(parents=True, exist_ok=True)
                name = kwargs.get("output_name", f"file-{timestamp}.png")
                p = out / name
                p.write_bytes(b"png")
                return str(p)

            cfg = NoteGeneratorConfig(output_dir=str(notes), cache_dir=str(cache), cleanup_policy="always")

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=ScreenshotLLMRouter()), \
                 patch("note_generator.generate_screenshot", side_effect=fake_generate_screenshot):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV4x?p=6",
                    output_format=["summary", "screenshot"],
                    task_id="taskok03",
                )

            self.assertNotIn("*Screenshot-[", result.markdown)
            self.assertIn("assets/rag基本流程/file-", result.markdown)
            self.assertRegex(result.markdown, r"assets/rag基本流程/file-\d{17}(?:-\d+)?\.png")
            self.assertNotIn("*![](", result.markdown)
            self.assertIn("![](<assets/rag基本流程/file-", result.markdown)

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_custom_assets_dir_and_note_subdir(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV4.mp3"
            video_file = cache / "BV4.mp4"
            audio_file.write_bytes(b"audio")
            video_file.write_bytes(b"video")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV4x",
                        title="rag基本流程",
                        duration=90,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    return str(video_file)

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="截图测试",
                        segments=[TranscriptSegment(start=5, end=10, text="截图测试")],
                    )

            class ScreenshotLLMRouter(DummyLLMRouter):
                def __init__(self):
                    super().__init__(
                        text_response=(
                            "## 核心概念\\n内容\\n"
                            "## 方法与步骤\\n内容 *Screenshot-[00:05]*\\n"
                            "## 常见误区/注意事项\\n内容\\n"
                            "## 实操要点\\n内容\\n"
                            "## 术语与速查\\n内容\\n"
                            "## AI 总结\\n内容"
                        )
                    )

            def fake_generate_screenshot(video_path, output_dir, timestamp, index, **kwargs):
                out = Path(output_dir)
                out.mkdir(parents=True, exist_ok=True)
                name = kwargs.get("output_name", f"file-{timestamp}.png")
                p = out / name
                p.write_bytes(b"png")
                return str(p)

            cfg = NoteGeneratorConfig(
                output_dir=str(notes),
                cache_dir=str(cache),
                cleanup_policy="always",
                assets_dir_name="attachments",
                note_subdir="courses/bilibili",
            )

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=ScreenshotLLMRouter()), \
                 patch("note_generator.generate_screenshot", side_effect=fake_generate_screenshot):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV4x?p=6",
                    output_format=["summary", "screenshot"],
                    task_id="taskok04",
                )

            self.assertIn("attachments/rag基本流程/file-", result.markdown)
            self.assertIn("![](<attachments/rag基本流程/file-", result.markdown)
            note_path = Path(result.output_path)
            self.assertTrue(note_path.exists())
            self.assertIn("courses", note_path.parts)
            self.assertIn("bilibili", note_path.parts)

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_auto_fill_references_from_cache_frames(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)
            (cache / "frames").mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV6.mp3"
            video_file = cache / "BV6.mp4"
            audio_file.write_bytes(b"audio")
            video_file.write_bytes(b"video")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV6x",
                        title="缓存截图补全课程",
                        duration=90,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    return str(video_file)

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="截图测试",
                        segments=[TranscriptSegment(start=5, end=10, text="截图测试")],
                    )

            class NoMarkerLLMRouter(DummyLLMRouter):
                def __init__(self):
                    super().__init__(
                        text_response=(
                            "## 核心概念\n内容\n"
                            "## 方法与步骤\n内容\n"
                            "## 常见误区/注意事项\n内容\n"
                            "## 实操要点\n内容\n"
                            "## 术语与速查\n内容\n"
                            "## AI 总结\n内容"
                        )
                    )

            def fake_generate_screenshot(video_path, output_dir, timestamp, index, **kwargs):
                out = Path(output_dir)
                out.mkdir(parents=True, exist_ok=True)

                # Vision/cache frames succeed
                if out.name == "frames":
                    p = out / f"screenshot_{index:04d}_{timestamp:06d}.jpg"
                    p.write_bytes(b"jpg")
                    return str(p)

                # Embed-to-assets fails, trigger auto-fill from cache frames
                raise RuntimeError("embed failed")

            cfg = NoteGeneratorConfig(
                output_dir=str(notes),
                cache_dir=str(cache),
                cleanup_policy="always",
                enable_vision=True,
            )

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=NoMarkerLLMRouter()), \
                 patch("note_generator.generate_screenshot", side_effect=fake_generate_screenshot):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV6x",
                    output_format=["summary", "screenshot"],
                    task_id="taskok06",
                )

            self.assertIn("## 截图一览", result.markdown)
            self.assertIn("![](<assets/缓存截图补全课程/file-", result.markdown)

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_screenshot_fallback_when_no_marker(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV5.mp3"
            video_file = cache / "BV5.mp4"
            audio_file.write_bytes(b"audio")
            video_file.write_bytes(b"video")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV5x",
                        title="截图回退课程",
                        duration=120,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    return str(video_file)

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="截图回退测试",
                        segments=[
                            TranscriptSegment(start=0, end=5, text="第一段"),
                            TranscriptSegment(start=30, end=35, text="第二段"),
                            TranscriptSegment(start=60, end=65, text="第三段"),
                        ],
                    )

            class NoMarkerLLMRouter(DummyLLMRouter):
                def __init__(self):
                    super().__init__(
                        text_response=(
                            "## 核心概念\n内容\n"
                            "## 方法与步骤\n内容\n"
                            "## 常见误区/注意事项\n内容\n"
                            "## 实操要点\n内容\n"
                            "## 术语与速查\n内容\n"
                            "## AI 总结\n内容"
                        )
                    )

            def fake_generate_screenshot(video_path, output_dir, timestamp, index, **kwargs):
                out = Path(output_dir)
                out.mkdir(parents=True, exist_ok=True)
                name = kwargs.get("output_name", f"file-{timestamp}.png")
                p = out / name
                p.write_bytes(b"png")
                return str(p)

            cfg = NoteGeneratorConfig(output_dir=str(notes), cache_dir=str(cache), cleanup_policy="always")

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=NoMarkerLLMRouter()), \
                 patch("note_generator.generate_screenshot", side_effect=fake_generate_screenshot):
                generator = NoteGenerator(cfg)
                result = generator.generate(
                    video_url="https://www.bilibili.com/video/BV5x",
                    output_format=["summary", "screenshot"],
                    task_id="taskok05",
                )

            self.assertIn("## 截图一览", result.markdown)
            self.assertIn("assets/截图回退课程/file-", result.markdown)
            self.assertIn("![](<assets/截图回退课程/file-", result.markdown)

    @patch("note_generator.resolve_ffmpeg", return_value="/usr/bin/ffmpeg")
    def test_llm_failure_writes_failed_status(self, _mock_which):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            notes = root / "notes"
            cache.mkdir(parents=True, exist_ok=True)
            notes.mkdir(parents=True, exist_ok=True)

            audio_file = cache / "BV3.mp3"
            audio_file.write_bytes(b"audio")

            class Downloader:
                def download_audio(self, *_):
                    return AudioMeta(
                        video_id="BV3x",
                        title="失败课程",
                        duration=20,
                        platform="bilibili",
                        file_path=str(audio_file),
                        raw_info={"tags": []},
                    )

                def download_video(self, *_):
                    return str(cache / "none.mp4")

                def download_subtitles(self, *_):
                    return TranscriptResult(
                        language="zh",
                        full_text="内容",
                        segments=[TranscriptSegment(start=0, end=3, text="内容")],
                    )

            class FailingLLMRouter(DummyLLMRouter):
                def summarize_text(self, **kwargs):
                    raise TimeoutError("glm timeout")

            cfg = NoteGeneratorConfig(output_dir=str(notes), cache_dir=str(cache), cleanup_policy="always")

            with patch("note_generator.BilibiliDownloader", return_value=Downloader()), \
                 patch("note_generator.get_transcriber", return_value=DummyTranscriber()), \
                 patch("note_generator.LLMRouter", return_value=FailingLLMRouter()):
                generator = NoteGenerator(cfg)
                with self.assertRaises(TimeoutError):
                    generator.generate(
                        video_url="https://www.bilibili.com/video/BV3x",
                        output_format=["summary"],
                        task_id="taskfail1",
                    )

            status_file = cache / "taskfail1.status.json"
            self.assertTrue(status_file.exists())
            status = json.loads(status_file.read_text(encoding="utf-8"))
            self.assertEqual(status.get("status"), "failed")


if __name__ == "__main__":
    unittest.main()
