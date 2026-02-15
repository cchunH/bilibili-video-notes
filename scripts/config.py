#!/usr/bin/env python3
"""Application configuration loader with env compatibility."""

from __future__ import annotations

import os
import re
import logging
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv():
        return False

load_dotenv()

logger = logging.getLogger(__name__)


def _first_non_empty(*values: Optional[str]) -> Optional[str]:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and value.strip() == "":
            continue
        return value
    return None


def _env(*keys: str) -> Optional[str]:
    for key in keys:
        value = os.getenv(key)
        if value is not None and value != "":
            return value
    return None


def _bool_env(*keys: str, default: bool = False) -> bool:
    value = _env(*keys)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(*keys: str, default: int) -> int:
    value = _env(*keys)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _normalize_path(raw: str) -> Path:
    """Normalize user path and support Windows drive path under Linux runtime."""
    value = (raw or "").strip()
    if not value:
        return Path.cwd()

    # Convert windows style path like D:/Notes or D:\\Notes only for non-Windows runtime.
    if os.name != "nt":
        match = re.match(r"^([A-Za-z]):[\\\\/](.*)$", value)
        if match:
            drive = match.group(1).lower()
            rest = match.group(2).replace("\\", "/")
            candidate = Path(f"/mnt/{drive}/{rest}")
        else:
            candidate = Path(value).expanduser()
    else:
        if re.match(r"^[A-Za-z]:[\\\\/]", value):
            return Path(str(PureWindowsPath(value)))
        candidate = Path(value).expanduser()

    try:
        resolved = candidate.resolve(strict=False)
    except Exception as exc:
        logger.warning("路径解析警告(%s): %s", candidate, exc)
        return candidate

    probe = resolved
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent

    if probe.exists() and not os.access(probe, os.W_OK):
        logger.warning("路径可能不可写: %s", resolved)

    return resolved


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


def _safe_cwd_join(name: str) -> str:
    try:
        return str(Path.cwd() / name)
    except Exception:
        return os.path.join(os.getcwd(), name)


def _default_output_dir() -> str:
    # Prefer explicit env if configured.
    configured = _env("OUTPUT_DIR")
    if configured:
        return configured

    # User-friendly fallback on machines that keep notes on D drive.
    candidates = ["D:/Notes"] if os.name == "nt" else ["/mnt/d/Notes"]
    for candidate in candidates:
        try:
            if Path(candidate).exists():
                return candidate
        except Exception:
            continue

    return _safe_cwd_join("notes")


def _provider_key_env(provider: str) -> Optional[str]:
    provider = (provider or "").lower()
    key_map = {
        "openai": "OPENAI_API_KEY",
        "glm": "GLM_API_KEY",
        "zhipu": "ZHIPU_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "qwen": "QWEN_API_KEY",
        "moonshot": "MOONSHOT_API_KEY",
    }
    env_key = key_map.get(provider)
    return os.getenv(env_key) if env_key else None


def mask_secret(secret: Optional[str]) -> str:
    if not secret:
        return "<empty>"
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}...{secret[-4:]}"


@dataclass
class LLMSettings:
    provider: str
    api_key: Optional[str]
    base_url: str
    text_model: str
    vision_model: str
    enable_thinking: bool


@dataclass
class PathSettings:
    output_dir: Path
    cache_dir: Path
    cookies_file: str
    assets_dir_name: str
    note_subdir: str


@dataclass
class PipelineSettings:
    enable_vision: bool
    cleanup_policy: str
    max_screenshots: int


@dataclass
class AppConfig:
    llm: LLMSettings
    paths: PathSettings
    pipeline: PipelineSettings
    transcriber_type: str
    whisper_model: str
    device: str

    @classmethod
    def from_sources(
        cls,
        *,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        text_model: Optional[str] = None,
        model_compat: Optional[str] = None,
        vision_model: Optional[str] = None,
        enable_vision: Optional[bool] = None,
        enable_thinking: Optional[bool] = None,
        output_dir: Optional[str] = None,
        cache_dir: Optional[str] = None,
        cookies_file: Optional[str] = None,
        assets_dir_name: Optional[str] = None,
        note_subdir: Optional[str] = None,
        transcriber_type: Optional[str] = None,
        whisper_model: Optional[str] = None,
        device: Optional[str] = None,
        max_screenshots: Optional[int] = None,
        cleanup_policy: Optional[str] = None,
    ) -> "AppConfig":
        resolved_provider = (
            _first_non_empty(provider, _env("LLM_PROVIDER"), "glm") or "glm"
        ).lower()

        resolved_api_key = _first_non_empty(
            api_key,
            _env("LLM_API_KEY"),
            _provider_key_env(resolved_provider),
            _env("OPENAI_API_KEY"),
        )

        resolved_api_base = _first_non_empty(
            api_base,
            _env("LLM_BASE_URL", "BASE_URL"),
            "https://open.bigmodel.cn/api/paas/v4",
        )

        resolved_text_model = _first_non_empty(
            text_model,
            model_compat,
            _env("LLM_TEXT_MODEL", "LLM_MODEL", "MODEL_NAME"),
            "glm-4.7-flash",
        )

        resolved_vision_model = _first_non_empty(
            vision_model,
            _env("LLM_VISION_MODEL"),
            "glm-4.6v-flashx",
        )

        resolved_enable_vision = (
            enable_vision
            if enable_vision is not None
            else _bool_env("ENABLE_VISION", default=False)
        )

        resolved_enable_thinking = (
            enable_thinking
            if enable_thinking is not None
            else _bool_env("LLM_ENABLE_THINKING", default=False)
        )

        resolved_output_dir = _normalize_path(
            _first_non_empty(output_dir, _default_output_dir()) or _default_output_dir()
        )
        resolved_cache_dir = _normalize_path(
            _first_non_empty(cache_dir, _env("CACHE_DIR"), _safe_cwd_join("cache")) or _safe_cwd_join("cache")
        )
        resolved_cookies = _first_non_empty(cookies_file, _env("COOKIES_FILE"), "cookies.txt") or "cookies.txt"
        resolved_assets_dir_name = _normalize_rel_setting(
            _first_non_empty(assets_dir_name, _env("ASSETS_DIR_NAME"), "assets"),
            default="assets",
        )
        resolved_note_subdir = _normalize_rel_setting(
            _first_non_empty(note_subdir, _env("NOTE_SUBDIR"), ""),
            default="",
        )

        resolved_transcriber = _first_non_empty(
            transcriber_type, _env("TRANSCRIBER_TYPE"), "fast-whisper"
        ) or "fast-whisper"
        resolved_whisper = _first_non_empty(
            whisper_model, _env("WHISPER_MODEL"), "base"
        ) or "base"
        resolved_device = _first_non_empty(device, _env("WHISPER_DEVICE"), "auto") or "auto"

        resolved_max_screenshots = (
            max_screenshots
            if max_screenshots is not None
            else _int_env("MAX_SCREENSHOTS", "MAX_FRAMES", default=12)
        )

        resolved_cleanup = (
            _first_non_empty(cleanup_policy, _env("CLEANUP_POLICY"), "always")
            or "always"
        )

        return cls(
            llm=LLMSettings(
                provider=resolved_provider,
                api_key=resolved_api_key,
                base_url=resolved_api_base,
                text_model=resolved_text_model,
                vision_model=resolved_vision_model,
                enable_thinking=resolved_enable_thinking,
            ),
            paths=PathSettings(
                output_dir=resolved_output_dir,
                cache_dir=resolved_cache_dir,
                cookies_file=resolved_cookies,
                assets_dir_name=resolved_assets_dir_name,
                note_subdir=resolved_note_subdir,
            ),
            pipeline=PipelineSettings(
                enable_vision=resolved_enable_vision,
                cleanup_policy=resolved_cleanup,
                max_screenshots=resolved_max_screenshots,
            ),
            transcriber_type=resolved_transcriber,
            whisper_model=resolved_whisper,
            device=resolved_device,
        )

    def cli_summary(self) -> str:
        return (
            f"provider={self.llm.provider}, "
            f"text_model={self.llm.text_model}, "
            f"vision_model={self.llm.vision_model}, "
            f"vision={self.pipeline.enable_vision}, "
            f"thinking={self.llm.enable_thinking}, "
            f"base={self.llm.base_url}, "
            f"api_key={mask_secret(self.llm.api_key)}, "
            f"output={self.paths.output_dir}, "
            f"note_subdir={self.paths.note_subdir or '<none>'}, "
            f"assets_dir={self.paths.assets_dir_name}, "
            f"cache={self.paths.cache_dir}, "
            f"cleanup={self.pipeline.cleanup_policy}"
        )
