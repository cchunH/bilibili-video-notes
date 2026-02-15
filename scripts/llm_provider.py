#!/usr/bin/env python3
"""LLM providers with OpenAI-compatible API support."""

from __future__ import annotations

import os
import logging
from typing import List, Optional
from dataclasses import dataclass
from abc import ABC, abstractmethod

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv():
        return False

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    provider: str = "openai"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 4096

    def __post_init__(self):
        if not self.api_key:
            self.api_key = self._get_default_api_key()
        if not self.base_url:
            self.base_url = self._get_default_base_url()
        if not self.model_name:
            self.model_name = self._get_default_model()

    def _get_default_api_key(self) -> Optional[str]:
        key_map = {
            "openai": "OPENAI_API_KEY",
            "glm": "GLM_API_KEY",
            "zhipu": "ZHIPU_API_KEY",
            "deepseek": "DEEPSEEK_API_KEY",
            "qwen": "QWEN_API_KEY",
            "moonshot": "MOONSHOT_API_KEY",
            "ollama": None,
        }
        env_key = key_map.get(self.provider)
        if env_key:
            return os.getenv(env_key)
        return os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")

    def _get_default_base_url(self) -> str:
        url_map = {
            "openai": "https://api.openai.com/v1",
            "glm": "https://open.bigmodel.cn/api/paas/v4",
            "zhipu": "https://open.bigmodel.cn/api/paas/v4",
            "deepseek": "https://api.deepseek.com/v1",
            "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "ollama": "http://localhost:11434/v1",
            "moonshot": "https://api.moonshot.cn/v1",
        }
        return os.getenv("LLM_BASE_URL") or os.getenv("BASE_URL") or url_map.get(self.provider, "https://api.openai.com/v1")

    def _get_default_model(self) -> str:
        model_map = {
            "openai": "gpt-4o",
            "glm": "glm-4.7-flash",
            "zhipu": "glm-4.7-flash",
            "deepseek": "deepseek-chat",
            "qwen": "qwen-turbo",
            "ollama": "llama3",
            "moonshot": "moonshot-v1-8k",
        }
        return os.getenv("LLM_MODEL") or os.getenv("MODEL_NAME") or model_map.get(self.provider, "gpt-4o")


class LLMProvider(ABC):
    def __init__(self, config: LLMConfig):
        self.config = config

    @abstractmethod
    def chat(self, messages: List[dict], **kwargs) -> str:
        pass

    @abstractmethod
    def chat_with_images(self, messages: List[dict], image_urls: List[str], **kwargs) -> str:
        pass


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._init_client()

    def _init_client(self):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError("需要安装 openai: pip install openai") from exc

        import httpx

        http_client_kwargs = {"timeout": httpx.Timeout(300.0)}
        proxy_url = os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY") or os.getenv("ALL_PROXY")
        if proxy_url:
            http_client_kwargs["proxy"] = proxy_url

        self.client = OpenAI(
            api_key=self.config.api_key or "dummy",
            base_url=self.config.base_url,
            http_client=httpx.Client(**http_client_kwargs),
        )

    def _normalize_content(self, content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            chunks: List[str] = []
            for item in content:
                if isinstance(item, str):
                    chunks.append(item)
                elif isinstance(item, dict):
                    text = item.get("text")
                    if text:
                        chunks.append(str(text))
            return "\n".join(chunks).strip()
        if content is None:
            return ""
        return str(content)

    def chat(self, messages: List[dict], **kwargs) -> str:
        request = {
            "model": self.config.model_name,
            "messages": messages,
            "temperature": kwargs.get("temperature", self.config.temperature),
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "timeout": kwargs.get("timeout", 120.0),
        }
        extra_body = kwargs.get("extra_body")
        if extra_body:
            request["extra_body"] = extra_body

        response = self.client.chat.completions.create(**request)
        message = response.choices[0].message
        return self._normalize_content(getattr(message, "content", "")).strip()

    def chat_with_images(self, messages: List[dict], image_urls: List[str], **kwargs) -> str:
        content = []
        for msg in messages:
            if msg.get("role") != "user":
                continue
            raw_content = msg.get("content")
            if isinstance(raw_content, str):
                content.append({"type": "text", "text": raw_content})
            elif isinstance(raw_content, list):
                for item in raw_content:
                    if isinstance(item, dict):
                        content.append(item)

        for url in image_urls:
            content.append({"type": "image_url", "image_url": {"url": url, "detail": "auto"}})

        multimodal_messages = [{"role": "user", "content": content}]
        return self.chat(multimodal_messages, **kwargs)


class GLMProvider(OpenAICompatibleProvider):
    def __init__(self, config: LLMConfig = None):
        super().__init__(config or LLMConfig(provider="glm"))


class DeepSeekProvider(OpenAICompatibleProvider):
    def __init__(self, config: LLMConfig = None):
        super().__init__(config or LLMConfig(provider="deepseek"))


class QwenProvider(OpenAICompatibleProvider):
    def __init__(self, config: LLMConfig = None):
        super().__init__(config or LLMConfig(provider="qwen"))


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self, config: LLMConfig = None):
        config = config or LLMConfig(provider="ollama")
        config.api_key = "dummy"
        super().__init__(config)


class MoonshotProvider(OpenAICompatibleProvider):
    def __init__(self, config: LLMConfig = None):
        super().__init__(config or LLMConfig(provider="moonshot"))


PROVIDERS = {
    "openai": OpenAICompatibleProvider,
    "glm": GLMProvider,
    "zhipu": GLMProvider,
    "deepseek": DeepSeekProvider,
    "qwen": QwenProvider,
    "ollama": OllamaProvider,
    "moonshot": MoonshotProvider,
}


def get_llm_provider(provider: str = None, config: LLMConfig = None, **kwargs) -> LLMProvider:
    if config is None:
        provider_name = (provider or kwargs.get("provider") or "openai").lower()
        config = LLMConfig(
            provider=provider_name,
            api_key=kwargs.get("api_key"),
            base_url=kwargs.get("base_url"),
            model_name=kwargs.get("model_name"),
            temperature=kwargs.get("temperature", 0.7),
            max_tokens=kwargs.get("max_tokens", 4096),
        )
    else:
        provider_name = config.provider.lower()

    provider_cls = PROVIDERS.get(provider_name)
    if not provider_cls:
        supported = ", ".join(sorted(PROVIDERS))
        raise ValueError(f"不支持的 LLM 提供商: {provider_name}，支持: {supported}")
    return provider_cls(config)


def list_providers() -> List[str]:
    return sorted(PROVIDERS.keys())
