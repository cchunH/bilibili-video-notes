#!/usr/bin/env python3
"""LLM routing for text-first and optional vision summarization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from llm_provider import LLMConfig, get_llm_provider
from models import TranscriptSegment
from prompt_builder import build_text_messages, build_vision_messages


@dataclass
class LLMRouterConfig:
    provider: str
    api_key: Optional[str]
    base_url: Optional[str]
    text_model: str
    vision_model: str
    enable_thinking: bool = False
    temperature: float = 0.7
    max_tokens: int = 4096


class LLMRouter:
    def __init__(self, config: LLMRouterConfig):
        self.config = config

    def _extra_body(self) -> Optional[dict]:
        if self.config.enable_thinking and self.config.provider in {"glm", "zhipu"}:
            return {"thinking": {"type": "enabled"}}
        return None

    def _get_client(self, model_name: str):
        return get_llm_provider(
            config=LLMConfig(
                provider=self.config.provider,
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                model_name=model_name,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
        )

    def summarize_text(
        self,
        *,
        video_title: str,
        segments: List[TranscriptSegment],
        tags: Optional[List[str]],
        output_format: List[str],
        style: str,
        extras: Optional[str],
    ) -> str:
        messages = build_text_messages(
            video_title=video_title,
            segments=segments,
            tags=tags or [],
            output_format=output_format,
            style=style,
            extras=extras,
        )
        client = self._get_client(self.config.text_model)
        return client.chat(
            messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            extra_body=self._extra_body(),
        )

    def summarize_with_vision(
        self,
        *,
        video_title: str,
        segments: List[TranscriptSegment],
        tags: Optional[List[str]],
        output_format: List[str],
        style: str,
        extras: Optional[str],
        image_urls: List[str],
    ) -> str:
        if not image_urls:
            return self.summarize_text(
                video_title=video_title,
                segments=segments,
                tags=tags,
                output_format=output_format,
                style=style,
                extras=extras,
            )

        messages = build_vision_messages(
            video_title=video_title,
            segments=segments,
            tags=tags or [],
            output_format=output_format,
            style=style,
            extras=extras,
            image_urls=image_urls,
        )
        client = self._get_client(self.config.vision_model)
        return client.chat(
            messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            extra_body=self._extra_body(),
        )
