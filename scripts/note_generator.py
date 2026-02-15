#!/usr/bin/env python3
"""Core workflow orchestrator for video-to-note generation."""

from __future__ import annotations

import os
import uuid
import logging
import shutil
import re
from pathlib import Path
from typing import List, Optional, Tuple
from datetime import datetime

from bilibili_downloader import BilibiliDownloader, DownloadConfig
from llm_router import LLMRouter, LLMRouterConfig
from models import AudioMeta, TranscriptResult, NoteResult, TaskStatus
from note_helper import (
    replace_content_markers,
    extract_screenshot_markers,
    format_time,
    generate_toc,
)
from transcriber import get_transcriber
from video_processor import (
    ScreenshotError,
    encode_images_to_base64,
    generate_screenshot,
)
from system_tools import resolve_ffmpeg

logger = logging.getLogger(__name__)


class NoteGeneratorConfig:
    """Runtime config for note generator."""

    def __init__(
        self,
        output_dir: Optional[str] = None,
        cache_dir: Optional[str] = None,
        cookies_file: str = "cookies.txt",
        assets_dir_name: str = "assets",
        note_subdir: str = "",
        transcriber_type: str = "fast-whisper",
        whisper_model: str = "base",
        device: str = "auto",
        llm_provider: str = "glm",
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        text_model: Optional[str] = None,
        vision_model: Optional[str] = None,
        enable_vision: bool = False,
        enable_thinking: bool = False,
        cleanup_policy: str = "always",
        max_screenshots: int = 12,
    ):
        self.output_dir = Path(output_dir or os.getenv("OUTPUT_DIR", Path.cwd() / "notes")).resolve()
        self.cache_dir = Path(cache_dir or os.getenv("CACHE_DIR", Path.cwd() / "cache")).resolve()
        self.cookies_file = cookies_file or os.getenv("COOKIES_FILE", "cookies.txt")
        raw_assets_dir_name = assets_dir_name or os.getenv("ASSETS_DIR_NAME", "assets")
        self.assets_dir_name = self._normalize_rel_setting(raw_assets_dir_name, default="assets")
        raw_note_subdir = note_subdir if note_subdir is not None else os.getenv("NOTE_SUBDIR", "")
        self.note_subdir = self._normalize_rel_setting(raw_note_subdir, default="")
        self.transcriber_type = transcriber_type or os.getenv("TRANSCRIBER_TYPE", "fast-whisper")
        self.whisper_model = whisper_model or os.getenv("WHISPER_MODEL", "base")
        self.device = device or os.getenv("WHISPER_DEVICE", "auto")

        self.llm_provider = llm_provider or os.getenv("LLM_PROVIDER", "glm")
        self.api_key = api_key or os.getenv("LLM_API_KEY") or os.getenv("GLM_API_KEY")
        self.api_base = api_base or os.getenv("LLM_BASE_URL") or os.getenv("BASE_URL")
        self.text_model = text_model or os.getenv("LLM_TEXT_MODEL") or os.getenv("LLM_MODEL") or os.getenv("MODEL_NAME") or "glm-4.7-flash"
        self.vision_model = vision_model or os.getenv("LLM_VISION_MODEL") or "glm-4.6v-flashx"

        self.enable_vision = enable_vision
        self.enable_thinking = enable_thinking
        self.cleanup_policy = cleanup_policy
        self.max_screenshots = max_screenshots

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _normalize_rel_setting(raw: Optional[str], default: str = "") -> str:
        value = (raw or "").strip().replace("\\", "/")
        if not value:
            return default

        parts = []
        for part in value.split("/"):
            part = part.strip()
            if not part or part in {".", ".."}:
                continue
            parts.append(part)

        normalized = "/".join(parts)
        return normalized or default


class NoteGenerator:
    """Orchestrates the end-to-end note generation workflow."""

    def __init__(self, config: Optional[NoteGeneratorConfig] = None):
        self.config = config or NoteGeneratorConfig()
        self.video_path: Optional[str] = None
        self.audio_path: Optional[str] = None

        try:
            self.downloader = BilibiliDownloader(
                DownloadConfig(cookies_file=self.config.cookies_file, output_dir=str(self.config.cache_dir))
            )
            self.downloader_error: Optional[Exception] = None
        except Exception as exc:
            self.downloader = None
            self.downloader_error = exc

        # Lazy-load transcriber only when subtitle fallback is required.
        self.transcriber = None
        self.transcriber_error: Optional[Exception] = None

        self.llm_router = LLMRouter(
            LLMRouterConfig(
                provider=self.config.llm_provider,
                api_key=self.config.api_key,
                base_url=self.config.api_base,
                text_model=self.config.text_model,
                vision_model=self.config.vision_model,
                enable_thinking=self.config.enable_thinking,
            )
        )

    def generate(
        self,
        video_url: str,
        platform: str = "bilibili",
        output_format: Optional[List[str]] = None,
        style: str = "detailed",
        extras: Optional[str] = None,
        obsidian_dir: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> NoteResult:
        task_id = task_id or str(uuid.uuid4())[:8]
        formats = output_format or ["link", "summary"]

        try:
            self._update_status(task_id, "parsing", "解析视频链接")

            audio_meta, active_formats = self.prepare_media(task_id, video_url, formats)
            transcript = self.build_transcript(task_id, video_url, audio_meta.file_path)

            markdown = self.generate_knowledge_note(
                task_id=task_id,
                audio_meta=audio_meta,
                transcript=transcript,
                output_format=active_formats,
                style=style,
                extras=extras,
            )

            markdown, output_path = self.post_process_and_save(
                task_id=task_id,
                markdown=markdown,
                output_format=active_formats,
                audio_meta=audio_meta,
                transcript=transcript,
                platform=platform,
                obsidian_dir=obsidian_dir,
            )

            self._update_status(task_id, "success", f"完成: {output_path}")
            return NoteResult(
                markdown=markdown,
                transcript=transcript,
                audio_meta=audio_meta,
                output_path=output_path,
            )

        except Exception as exc:
            logger.error("生成笔记失败: %s", exc)
            self._update_status(task_id, "failed", str(exc))
            raise
        finally:
            self.cleanup(task_id)

    def prepare_media(self, task_id: str, video_url: str, formats: List[str]) -> Tuple[AudioMeta, List[str]]:
        self._preflight_checks()
        active_formats = list(formats)

        self._update_status(task_id, "downloading", "下载音频")
        audio_meta = self._download_audio(video_url)
        self.audio_path = audio_meta.file_path

        need_video = ("screenshot" in active_formats) or self.config.enable_vision
        if need_video:
            self._update_status(task_id, "downloading_video", "下载视频用于截图/视觉分析")
            try:
                self.video_path = self._download_video(video_url)
                audio_meta.video_path = self.video_path
            except Exception as exc:
                logger.warning("视频下载失败，自动降级为纯文本流程: %s", exc)
                self.video_path = None
                if "screenshot" in active_formats:
                    active_formats = [fmt for fmt in active_formats if fmt != "screenshot"]

        return audio_meta, active_formats

    def build_transcript(self, task_id: str, video_url: str, audio_path: str) -> TranscriptResult:
        self._update_status(task_id, "transcribing", "获取字幕或转写")
        transcript = self._get_transcript(video_url, audio_path)
        if not transcript or not transcript.full_text.strip():
            raise RuntimeError("转录结果为空，无法生成笔记")
        return transcript

    def generate_knowledge_note(
        self,
        *,
        task_id: str,
        audio_meta: AudioMeta,
        transcript: TranscriptResult,
        output_format: List[str],
        style: str,
        extras: Optional[str],
    ) -> str:
        self._update_status(task_id, "summarizing", "AI 总结")

        raw_tags = audio_meta.raw_info.get("tags", []) if audio_meta.raw_info else []
        vision_images = self.optional_visual_enhance(transcript)

        if self.config.enable_vision and vision_images:
            markdown = self.llm_router.summarize_with_vision(
                video_title=audio_meta.title,
                segments=transcript.segments,
                tags=raw_tags,
                output_format=output_format,
                style=style,
                extras=extras,
                image_urls=vision_images,
            )
        else:
            markdown = self.llm_router.summarize_text(
                video_title=audio_meta.title,
                segments=transcript.segments,
                tags=raw_tags,
                output_format=output_format,
                style=style,
                extras=extras,
            )

        markdown = (markdown or "").strip()
        if not markdown:
            raise RuntimeError("LLM 返回空内容")

        if "toc" in output_format:
            toc = generate_toc(markdown)
            if toc:
                markdown = f"{toc}\n\n{markdown}"

        return markdown

    def optional_visual_enhance(self, transcript: TranscriptResult) -> List[str]:
        if not self.config.enable_vision or not self.video_path:
            return []

        timestamps: List[int] = []
        if transcript.segments:
            stride = max(1, len(transcript.segments) // 6)
            for seg in transcript.segments[::stride]:
                timestamps.append(max(0, int(seg.start)))
        timestamps = sorted(set(timestamps))[:6]

        if not timestamps:
            return []

        image_paths: List[str] = []
        vision_dir = self.config.cache_dir / "frames"
        for idx, ts in enumerate(timestamps):
            try:
                image_paths.append(generate_screenshot(self.video_path, str(vision_dir), ts, idx))
            except PermissionError as exc:
                logger.error("视觉增强截图权限不足(%s): %s", ts, exc)
            except ScreenshotError as exc:
                logger.warning("视觉增强截图失败(%s): %s", ts, exc)
            except Exception as exc:
                logger.warning("视觉增强截图异常(%s): %s", ts, exc)

        if not image_paths:
            return []

        return encode_images_to_base64(image_paths)

    def post_process_and_save(
        self,
        *,
        task_id: str,
        markdown: str,
        output_format: List[str],
        audio_meta: AudioMeta,
        transcript: TranscriptResult,
        platform: str,
        obsidian_dir: Optional[str],
    ) -> Tuple[str, str]:
        output_root = self._resolve_output_root(obsidian_dir)
        note_file_name = self._safe_title(audio_meta.title)

        self._update_status(task_id, "postprocessing", "后处理标记")
        markdown = self._post_process(
            markdown,
            output_format,
            audio_meta,
            transcript,
            platform,
            output_root=output_root,
            note_file_name=note_file_name,
        )
        if "screenshot" in output_format:
            markdown = self._ensure_screenshot_references(
                markdown,
                output_root=output_root,
                note_file_name=note_file_name,
            )

        self._update_status(task_id, "saving", "写入 Obsidian")
        output_path = self._save_to_obsidian(
            markdown,
            audio_meta,
            obsidian_dir=obsidian_dir,
            output_root=output_root,
            note_file_name=note_file_name,
        )
        return markdown, output_path

    def _resolve_output_root(self, obsidian_dir: Optional[str]) -> Path:
        base_root = Path(obsidian_dir).expanduser().resolve() if obsidian_dir else self.config.output_dir
        if self.config.note_subdir:
            return base_root / self.config.note_subdir
        return base_root

    def cleanup(self, task_id: Optional[str] = None):
        if self.config.cleanup_policy != "always":
            return

        cleaned: List[str] = []
        for path_str in [self.video_path, self.audio_path]:
            if not path_str:
                continue
            path = Path(path_str)
            if path.exists():
                try:
                    path.unlink()
                    cleaned.append(str(path))
                except Exception as exc:
                    logger.warning("清理失败(%s): %s", path, exc)

        if task_id and cleaned:
            logger.info("任务 %s 清理完成: %s", task_id, ", ".join(cleaned))

    def _preflight_checks(self):
        if self.downloader_error:
            raise RuntimeError(f"下载器初始化失败: {self.downloader_error}")

        ffmpeg_cmd = resolve_ffmpeg()
        if not ffmpeg_cmd:
            raise RuntimeError("缺少 ffmpeg，请安装并加入 PATH，或设置 FFMPEG_BIN")

    def _update_status(self, task_id: str, status: str, message: Optional[str] = None):
        status_file = self.config.cache_dir / f"{task_id}.status.json"
        TaskStatus(task_id=task_id, status=status, message=message).save(status_file)

    def _download_audio(self, video_url: str) -> AudioMeta:
        return self.downloader.download_audio(video_url, str(self.config.cache_dir))

    def _download_video(self, video_url: str) -> str:
        return self.downloader.download_video(video_url, str(self.config.cache_dir))

    def _get_transcript(self, video_url: str, audio_path: str) -> TranscriptResult:
        transcript = self.downloader.download_subtitles(video_url)
        if transcript and transcript.full_text.strip():
            return transcript
        self._ensure_transcriber()
        return self.transcriber.transcript(audio_path)

    def _ensure_transcriber(self):
        if self.transcriber:
            return
        try:
            self.transcriber = get_transcriber(
                transcriber_type=self.config.transcriber_type,
                model_size=self.config.whisper_model,
                device=self.config.device,
            )
            self.transcriber_error = None
        except Exception as exc:
            self.transcriber_error = exc
            raise RuntimeError(
                f"字幕不可用且转写器初始化失败: {exc}. "
                "请安装转写依赖，例如: pip install faster-whisper modelscope"
            ) from exc

    def _post_process(
        self,
        markdown: str,
        output_format: List[str],
        audio_meta: AudioMeta,
        transcript: TranscriptResult,
        platform: str,
        output_root: Path,
        note_file_name: str,
    ) -> str:
        if "link" in output_format:
            markdown = replace_content_markers(markdown, audio_meta.video_id, platform)

        if "screenshot" in output_format and self.video_path:
            markdown = self._replace_screenshot_markers(
                markdown,
                note_file_name=note_file_name,
                output_root=output_root,
                transcript=transcript,
            )

        return markdown

    def _ensure_screenshot_references(
        self,
        markdown: str,
        output_root: Path,
        note_file_name: str,
    ) -> str:
        if self._contains_image_markdown(markdown):
            return markdown

        assets_rel_root = self.config.assets_dir_name
        assets_dir = output_root / Path(assets_rel_root) / note_file_name
        assets_dir.mkdir(parents=True, exist_ok=True)

        images = self._list_image_files(assets_dir)
        if not images:
            copied = self._promote_cache_frames_to_assets(assets_dir)
            images = self._list_image_files(assets_dir) if copied else []

        if not images:
            return markdown

        preview_lines = ["## 截图一览", ""]
        for image in images[: self.config.max_screenshots]:
            rel = f"{assets_rel_root}/{note_file_name}/{image.name}"
            time_text = self._extract_time_hint(image.name)
            if time_text:
                preview_lines.append(f"- {self._image_markdown(rel)} - 时间: {time_text}")
            else:
                preview_lines.append(f"- {self._image_markdown(rel)}")

        preview_block = "\n".join(preview_lines).strip()
        if "## 截图一览" in markdown:
            return f"{markdown}\n\n### 自动补全截图引用\n\n" + "\n".join(preview_lines[2:]) + "\n"
        return f"{markdown}\n\n{preview_block}\n"

    @staticmethod
    def _contains_image_markdown(markdown: str) -> bool:
        pattern = r"!\[[^\]]*\]\(<[^>]+>\)|!\[[^\]]*\]\([^)]+\)"
        return re.search(pattern, markdown or "") is not None

    @staticmethod
    def _list_image_files(directory: Path) -> List[Path]:
        if not directory.exists():
            return []
        files = [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]
        return sorted(files, key=lambda p: p.name)

    def _promote_cache_frames_to_assets(self, assets_dir: Path) -> int:
        frames_dir = self.config.cache_dir / "frames"
        if not frames_dir.exists():
            return 0

        frame_files = [
            p for p in sorted(frames_dir.iterdir(), key=lambda f: f.name)
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ]
        copied = 0
        for frame in frame_files[: self.config.max_screenshots]:
            dst_name = self._build_attachment_filename(assets_dir)
            dst = assets_dir / dst_name
            try:
                shutil.copy2(frame, dst)
                copied += 1
            except Exception as exc:
                logger.warning("复制缓存截图失败(%s): %s", frame, exc)
        if copied:
            logger.info("已从缓存补全截图引用: %s 张", copied)
        return copied

    @staticmethod
    def _extract_time_hint(filename: str) -> Optional[str]:
        # frame_0001_000121.jpg / screenshot_0001_000121.jpg
        match = re.search(r"_(\d{6})\.[A-Za-z0-9]+$", filename)
        if not match:
            return None
        raw = match.group(1)
        seconds = int(raw)
        return format_time(seconds)

    def _replace_screenshot_markers(
        self,
        markdown: str,
        note_file_name: str,
        output_root: Path,
        transcript: Optional[TranscriptResult] = None,
    ) -> str:
        markers = extract_screenshot_markers(markdown)

        assets_rel_root = self.config.assets_dir_name
        assets_dir = output_root / Path(assets_rel_root) / note_file_name
        assets_dir.mkdir(parents=True, exist_ok=True)

        if not markers:
            fallback_timestamps = self._select_fallback_screenshot_timestamps(transcript)
            if not fallback_timestamps:
                logger.info("未找到截图标记，且无法生成回退截图时间点")
                return markdown

            logger.info("未找到截图标记，启用自动截图回退: %s 张", len(fallback_timestamps))
            preview_lines = ["## 截图一览", ""]

            for idx, ts in enumerate(fallback_timestamps):
                try:
                    output_name = self._build_attachment_filename(assets_dir)
                    image_path = generate_screenshot(
                        self.video_path,
                        str(assets_dir),
                        ts,
                        idx,
                        output_name=output_name,
                        image_format="png",
                    )
                    rel = f"{assets_rel_root}/{note_file_name}/{Path(image_path).name}"
                    preview_lines.append(f"- {self._image_markdown(rel)} - 时间: {format_time(ts)}")
                except Exception as exc:
                    logger.warning("回退截图失败(%s): %s", ts, exc)
                    preview_lines.append(f"- `截图失败 {format_time(ts)}`")

            preview_block = "\n".join(preview_lines).strip()
            if preview_block:
                return f"{markdown}\n\n{preview_block}\n"
            return markdown

        unique_markers = []
        seen = set()
        for marker, ts in markers:
            key = (marker, ts)
            if key in seen:
                continue
            seen.add(key)
            unique_markers.append((marker, ts))

        if len(unique_markers) > self.config.max_screenshots:
            unique_markers = unique_markers[: self.config.max_screenshots]

        preview_lines = ["## 截图一览", ""]

        for idx, (marker, ts) in enumerate(unique_markers):
            try:
                output_name = self._build_attachment_filename(assets_dir)
                image_path = generate_screenshot(
                    self.video_path,
                    str(assets_dir),
                    ts,
                    idx,
                    output_name=output_name,
                    image_format="png",
                )
                rel = f"{assets_rel_root}/{note_file_name}/{Path(image_path).name}"
                markdown = markdown.replace(marker, self._image_markdown(rel), 1)
                preview_lines.append(f"- {self._image_markdown(rel)} - 时间: {format_time(ts)}")
            except Exception as exc:
                logger.warning("截图失败(%s): %s", ts, exc)
                markdown = markdown.replace(marker, f"`截图失败 {format_time(ts)}`", 1)

        preview_block = "\n".join(preview_lines).strip()
        if preview_block and "## 截图一览" not in markdown:
            markdown = f"{markdown}\n\n{preview_block}\n"

        return markdown

    def _select_fallback_screenshot_timestamps(self, transcript: Optional[TranscriptResult]) -> List[int]:
        if not transcript or not transcript.segments:
            return []

        segments = transcript.segments
        limit = min(max(1, self.config.max_screenshots), 6)
        stride = max(1, len(segments) // limit)

        timestamps: List[int] = []
        for seg in segments[::stride]:
            ts = max(0, int(seg.start))
            if ts == 0:
                ts = 2
            timestamps.append(ts)

        deduped: List[int] = []
        seen = set()
        for ts in timestamps:
            if ts in seen:
                continue
            seen.add(ts)
            deduped.append(ts)

        return deduped[:limit]

    def _save_to_obsidian(
        self,
        markdown: str,
        audio_meta: AudioMeta,
        obsidian_dir: Optional[str],
        output_root: Optional[Path] = None,
        note_file_name: Optional[str] = None,
    ) -> str:
        output_root = output_root or (
            Path(obsidian_dir).expanduser().resolve() if obsidian_dir else self.config.output_dir
        )
        output_root.mkdir(parents=True, exist_ok=True)

        filename = f"{note_file_name or self._safe_title(audio_meta.title)}.md"
        output_path = output_root / filename

        frontmatter = "\n".join(
            [
                "---",
                f"title: \"{audio_meta.title.replace(chr(34), '\\\"')}\"",
                f"date: {datetime.now().strftime('%Y-%m-%d')}",
                "tags: [学习笔记, 视频课程]",
                f"source: https://www.bilibili.com/video/{audio_meta.video_id}",
                f"duration: {audio_meta.duration}",
                "---",
                "",
            ]
        )

        output_path.write_text(frontmatter + markdown, encoding="utf-8")
        return str(output_path)

    @staticmethod
    def _build_attachment_filename(assets_dir: Path) -> str:
        now = datetime.now()
        base = now.strftime("%Y%m%d%H%M%S") + f"{now.microsecond // 1000:03d}"
        candidate = f"file-{base}.png"
        path = assets_dir / candidate
        inc = 1
        while path.exists():
            candidate = f"file-{base}-{inc}.png"
            path = assets_dir / candidate
            inc += 1
        return candidate

    @staticmethod
    def _image_markdown(rel_path: str) -> str:
        # Use angle-bracket autolink form so Markdown parser won't break on spaces/non-ASCII.
        return f"![](<{rel_path}>)"

    @staticmethod
    def _safe_title(title: str) -> str:
        cleaned = "".join(c for c in title if c.isalnum() or c in " _-").strip()
        return (cleaned or "video-note")[:80]


def generate_note(
    video_url: str,
    obsidian_dir: Optional[str] = None,
    style: str = "detailed",
    output_format: Optional[List[str]] = None,
) -> NoteResult:
    generator = NoteGenerator(NoteGeneratorConfig())
    return generator.generate(
        video_url=video_url,
        obsidian_dir=obsidian_dir,
        style=style,
        output_format=output_format or ["link", "summary"],
    )
