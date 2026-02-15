#!/usr/bin/env python3
"""
内容标记替换工具
参考 BiliNote 的 note_helper.py
支持多平台跳转链接生成
"""

import re
from typing import Optional, List, Tuple


def replace_content_markers(
    markdown: str,
    video_id: str,
    platform: str = 'bilibili'
) -> str:
    """
    替换 *Content-04:16*、Content-04:16 或 Content-[04:16] 为超链接

    :param markdown: 原始 Markdown 文本
    :param video_id: 视频 ID (BV号 或 YouTube ID)
    :param platform: 平台名称
    :return: 替换后的 Markdown
    """
    # 匹配三种形式：*Content-04:16*、Content-04:16、Content-[04:16]
    # 允许首尾星号，避免替换后残留 "*"
    pattern = r"\*?Content-(?:\[(\d{2}):(\d{2})\]|(\d{2}):(\d{2}))\*?"

    def replacer(match):
        mm = match.group(1) or match.group(3)
        ss = match.group(2) or match.group(4)
        total_seconds = int(mm) * 60 + int(ss)

        url = generate_jump_url(video_id, platform, total_seconds)
        return f"[原片 @ {mm}:{ss}]({url})"

    return re.sub(pattern, replacer, markdown)


def generate_jump_url(
    video_id: str,
    platform: str,
    seconds: int
) -> str:
    """
    生成视频跳转 URL

    :param video_id: 视频 ID
    :param platform: 平台名称
    :param seconds: 跳转秒数
    :return: 完整 URL
    """
    if platform == 'bilibili':
        # 处理多 P 视频: BVxxx_p6 -> BVxxx?p=6
        if "_p" in video_id and "?p=" not in video_id:
            video_id = video_id.replace("_p", "?p=", 1)
        base = f"https://www.bilibili.com/video/{video_id}"
        separator = "&" if "?" in base else "?"
        return f"{base}{separator}t={seconds}"

    elif platform == 'youtube':
        return f"https://www.youtube.com/watch?v={video_id}&t={seconds}s"

    elif platform == 'douyin':
        return f"https://www.douyin.com/video/{video_id}"

    else:
        return f"#t={seconds}"


def extract_screenshot_markers(markdown: str) -> List[Tuple[str, int]]:
    """
    提取所有 *Screenshot-[mm:ss] 标记

    :param markdown: Markdown 文本
    :return: [(原始标记, 时间戳秒数), ...]
    """
    # 匹配多种格式，并兼容外层方括号:
    # *Screenshot-01:00*
    # *Screenshot-[01:00]*
    # [*Screenshot-[01:00]*]
    pattern = r"\[?\*?Screenshot-(?:\[(\d{2}):(\d{2})\]|(\d{2}):(\d{2}))\*?\]?"
    results = []

    for match in re.finditer(pattern, markdown):
        mm = match.group(1) or match.group(3)
        ss = match.group(2) or match.group(4)
        total_seconds = int(mm) * 60 + int(ss)
        results.append((match.group(0), total_seconds))

    return results


def replace_screenshot_markers(
    markdown: str,
    screenshot_map: dict
) -> str:
    """
    替换截图标记为实际图片链接

    :param markdown: 原始 Markdown
    :param screenshot_map: {时间戳秒数: 图片URL} 映射
    :return: 替换后的 Markdown
    """
    markers = extract_screenshot_markers(markdown)

    for marker, ts in markers:
        if ts in screenshot_map:
            img_url = screenshot_map[ts]
            markdown = markdown.replace(marker, f"![]({img_url})", 1)

    return markdown


def format_time(seconds: float) -> str:
    """格式化时间戳为 mm:ss 格式"""
    mm = int(seconds // 60)
    ss = int(seconds % 60)
    return f"{mm:02d}:{ss:02d}"


def format_time_detailed(seconds: float) -> str:
    """格式化时间戳为 HH:mm:ss 格式"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def parse_time(time_str: str) -> int:
    """
    解析时间字符串为秒数

    支持格式:
    - "30" -> 30 秒
    - "1:30" -> 90 秒
    - "01:30" -> 90 秒
    - "1:30:00" -> 5400 秒
    """
    parts = time_str.split(':')

    if len(parts) == 1:
        return int(parts[0])
    elif len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    elif len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])

    return 0


def build_segment_text(segments: list, include_time: bool = True) -> str:
    """
    构建段落文本，用于 GPT Prompt

    :param segments: TranscriptSegment 列表
    :param include_time: 是否包含时间戳
    :return: 格式化的文本
    """
    lines = []
    for seg in segments:
        if include_time:
            time_str = format_time(seg.start)
            lines.append(f"{time_str} - {seg.text.strip()}")
        else:
            lines.append(seg.text.strip())

    return "\n".join(lines)


def estimate_reading_time(text: str, wpm: int = 200) -> int:
    """
    估算阅读时间（分钟）

    :param text: 文本内容
    :param wpm: 每分钟阅读字数
    :return: 预计阅读时间（分钟）
    """
    # 中文按字数，英文按词数
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_words = len(re.findall(r'[a-zA-Z]+', text))

    total_words = chinese_chars + english_words
    return max(1, total_words // wpm)


def extract_code_blocks(markdown: str) -> List[dict]:
    """
    提取 Markdown 中的代码块

    :param markdown: Markdown 文本
    :return: [{'language': 'python', 'code': '...'}, ...]
    """
    pattern = r'```(\w*)\n(.*?)```'
    blocks = []

    for match in re.finditer(pattern, markdown, re.DOTALL):
        blocks.append({
            'language': match.group(1) or 'text',
            'code': match.group(2).strip()
        })

    return blocks


def extract_headings(markdown: str) -> List[dict]:
    """
    提取 Markdown 标题结构

    :param markdown: Markdown 文本
    :return: [{'level': 2, 'text': '标题'}, ...]
    """
    pattern = r'^(#{1,6})\s+(.+)$'
    headings = []

    for match in re.finditer(pattern, markdown, re.MULTILINE):
        level = len(match.group(1))
        text = match.group(2).strip()
        headings.append({'level': level, 'text': text})

    return headings


def generate_toc(markdown: str) -> str:
    """
    根据标题生成目录

    :param markdown: Markdown 文本
    :return: 目录 Markdown
    """
    headings = extract_headings(markdown)

    if not headings:
        return ""

    toc_lines = ["## 目录\n"]

    for h in headings:
        indent = "  " * (h['level'] - 1)
        # 生成锚点链接
        anchor = h['text'].lower().replace(' ', '-').replace('/', '')
        anchor = re.sub(r'[^\w\u4e00-\u9fff-]', '', anchor)
        toc_lines.append(f"{indent}- [{h['text']}](#{anchor})")

    return "\n".join(toc_lines)
