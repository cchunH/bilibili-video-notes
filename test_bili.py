#!/usr/bin/env python3
"""测试 B站视频笔记生成"""

import sys
from pathlib import Path

# 添加 scripts 到路径
sys.path.insert(0, str(Path(__file__).parent / "scripts"))

from note_generator import generate_note

# 视频链接 - 使用不带参数的URL
video_url = "https://www.bilibili.com/video/BV12auGzHEcy"

print("=" * 60)
print("B站视频笔记生成测试")
print("=" * 60)
print(f"视频: {video_url}")
print()

result = generate_note(
    video_url=video_url,
    obsidian_dir="D:/Notes",
    style="detailed",
    output_format=['summary']  # 只生成摘要，不需要截图（需要 ffmpeg）
)

print()
print("=" * 60)
print("生成完成！")
print(f"文件: {result}")
print()
print("=" * 60)
