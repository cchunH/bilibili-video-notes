#!/usr/bin/env python3
"""Prompt builder for knowledge-centric note generation."""

from __future__ import annotations

from typing import List, Optional

from models import TranscriptSegment
from note_helper import format_time


NOTE_FORMATS = {
    "toc": {
        "label": "目录",
        "instruction": "在文档开头输出自动目录，基于二级与三级标题。",
    },
    "link": {
        "label": "原片跳转",
        "instruction": "为关键章节标题附加时间标记，格式必须为 `*Content-[mm:ss]`。",
    },
    "screenshot": {
        "label": "原片截图",
        "instruction": (
            "仅在视觉信息能显著提升理解时插入截图占位符，格式必须为 `*Screenshot-[mm:ss]`，"
            "不要输出任何 assets 路径。"
        ),
    },
    "summary": {
        "label": "AI总结",
        "instruction": "文末追加 `## AI 总结`，给出精炼结论与学习建议。",
    },
}

NOTE_STYLES = {
    "minimal": {
        "label": "精简",
        "instruction": "用简洁语言表达，保留核心信息，避免冗余叙述。",
    },
    "detailed": {
        "label": "详细",
        "instruction": "完整覆盖关键知识点，必要时加入步骤、示例、边界条件。",
    },
    "academic": {
        "label": "学术",
        "instruction": "使用严谨、客观、术语一致的表达方式。",
    },
    "tutorial": {
        "label": "教程",
        "instruction": "突出操作步骤、实操注意事项和可复现流程。",
    },
    "business": {
        "label": "商业",
        "instruction": "强调决策要点、指标、风险与行动建议。",
    },
    "meeting_minutes": {
        "label": "会议纪要",
        "instruction": "强调议题、结论、行动项和负责人。",
    },
}


def build_segment_text(segments: List[TranscriptSegment]) -> str:
    lines = []
    for seg in segments:
        lines.append(f"{format_time(seg.start)} - {seg.text.strip()}")
    return "\n".join(lines)


def _format_instructions(output_format: Optional[List[str]]) -> str:
    if not output_format:
        return ""
    lines: List[str] = []
    for fmt in output_format:
        item = NOTE_FORMATS.get(fmt)
        if item:
            lines.append(f"- {item['instruction']}")
    return "\n".join(lines)


def _style_instruction(style: Optional[str]) -> str:
    if not style:
        return ""
    item = NOTE_STYLES.get(style)
    return item["instruction"] if item else ""


def build_knowledge_prompt(
    *,
    video_title: str,
    segments: List[TranscriptSegment],
    tags: Optional[List[str]] = None,
    output_format: Optional[List[str]] = None,
    style: Optional[str] = None,
    extras: Optional[str] = None,
    include_vision_hint: bool = False,
) -> str:
    tags_str = ", ".join(tags or []) or "无"
    transcript_text = build_segment_text(segments)
    format_rules = _format_instructions(output_format)
    style_rule = _style_instruction(style)

    vision_hint = ""
    if include_vision_hint:
        vision_hint = (
            "你会同时收到部分关键帧。请将图像仅作为证据补充，不要破坏知识结构与文本连贯性。"
        )

    extra_text = extras.strip() if extras else ""

    return f"""
你是专业课程学习笔记助手。你的目标是把视频转录内容重构为“知识点导向文档”，而不是按讲解时间顺序复述。

视频标题：{video_title}
标签：{tags_str}

请执行两阶段任务：
阶段A（抽取）：先从原始转录中抽取知识点清单，识别概念、方法、步骤、注意事项、示例与术语。
阶段B（重组）：按知识结构输出最终 Markdown，不要输出阶段A过程或中间结果。

强制输出结构（按顺序）：
## 核心概念
## 方法与步骤
## 常见误区/注意事项
## 实操要点
## 术语与速查
## AI 总结

输出规则：
- 仅输出最终 Markdown，不要代码块包裹。
- 文本必须为中文，专有名词可保留英文。
- 删除口语、重复、广告、寒暄。
- 内容应完整且可用于复习。
- 若启用跳转标记，仅在关键章节标题后使用 `*Content-[mm:ss]`。
- 若启用截图，仅在确有视觉价值的章节插入 `*Screenshot-[mm:ss]`。
- 截图标记是可选增强，不能影响主文本完整性。
- 不要直接输出 `assets/...` 或文件名路径，系统会在后处理中替换为标准附件链接。
{vision_hint}

格式附加规则：
{format_rules or '- 无'}

风格要求：
{style_rule or '详细、清晰、结构化。'}

附加要求：
{extra_text or '无'}

以下是转录分段（时间 - 内容）：
---
{transcript_text}
---
""".strip()


def build_text_messages(
    *,
    video_title: str,
    segments: List[TranscriptSegment],
    tags: Optional[List[str]] = None,
    output_format: Optional[List[str]] = None,
    style: Optional[str] = None,
    extras: Optional[str] = None,
) -> List[dict]:
    prompt = build_knowledge_prompt(
        video_title=video_title,
        segments=segments,
        tags=tags,
        output_format=output_format,
        style=style,
        extras=extras,
        include_vision_hint=False,
    )
    return [{"role": "user", "content": prompt}]


def build_vision_messages(
    *,
    video_title: str,
    segments: List[TranscriptSegment],
    tags: Optional[List[str]] = None,
    output_format: Optional[List[str]] = None,
    style: Optional[str] = None,
    extras: Optional[str] = None,
    image_urls: Optional[List[str]] = None,
) -> List[dict]:
    prompt = build_knowledge_prompt(
        video_title=video_title,
        segments=segments,
        tags=tags,
        output_format=output_format,
        style=style,
        extras=extras,
        include_vision_hint=True,
    )

    content = [{"type": "text", "text": prompt}]
    for url in image_urls or []:
        content.append({
            "type": "image_url",
            "image_url": {"url": url, "detail": "auto"},
        })
    return [{"role": "user", "content": content}]


def build_gpt_prompt(
    video_title: str,
    segments: List[TranscriptSegment],
    tags: List[str] = None,
    output_format: List[str] = None,
    style: str = None,
    extras: str = None,
    video_img_urls: List[str] = None,
) -> str:
    return build_knowledge_prompt(
        video_title=video_title,
        segments=segments,
        tags=tags,
        output_format=output_format,
        style=style,
        extras=extras,
        include_vision_hint=bool(video_img_urls),
    )


def build_gpt_messages(
    video_title: str,
    segments: List[TranscriptSegment],
    tags: List[str] = None,
    output_format: List[str] = None,
    style: str = None,
    extras: str = None,
    video_img_urls: List[str] = None,
) -> List[dict]:
    if video_img_urls:
        return build_vision_messages(
            video_title=video_title,
            segments=segments,
            tags=tags,
            output_format=output_format,
            style=style,
            extras=extras,
            image_urls=video_img_urls,
        )
    return build_text_messages(
        video_title=video_title,
        segments=segments,
        tags=tags,
        output_format=output_format,
        style=style,
        extras=extras,
    )


def list_formats() -> List[dict]:
    return [{"value": k, "label": v["label"]} for k, v in NOTE_FORMATS.items()]


def list_styles() -> List[dict]:
    return [{"value": k, "label": v["label"]} for k, v in NOTE_STYLES.items()]
