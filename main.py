#!/usr/bin/env python3
"""Bilibili Video Notes CLI entrypoint."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

scripts_dir = Path(__file__).parent / "scripts"
sys.path.insert(0, str(scripts_dir))

from config import AppConfig
from note_generator import NoteGenerator, NoteGeneratorConfig


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="视频链接一键生成 Obsidian 学习笔记")
    parser.add_argument("video_url", help="视频链接，例如 B 站 BV 链接")
    parser.add_argument("-p", "--platform", default="bilibili", help="平台标识，默认 bilibili")
    parser.add_argument(
        "-f",
        "--format",
        nargs="*",
        default=["link", "screenshot", "toc", "summary"],
        help="输出格式: link screenshot toc summary",
    )
    parser.add_argument(
        "-s",
        "--style",
        default=os.getenv("NOTE_STYLE", "detailed"),
        help="笔记风格，例如 detailed/minimal/academic/tutorial",
    )
    parser.add_argument("-o", "--output", default=None, help="Obsidian 输出目录")
    parser.add_argument("-c", "--cache", default=None, help="缓存目录")
    parser.add_argument("--cookies", default=None, help="cookies 文件路径（可选）")
    parser.add_argument("--assets-dir-name", default=None, help="附件目录名（默认 assets）")
    parser.add_argument("--note-subdir", default=None, help="笔记子目录（相对 output）")

    parser.add_argument("--provider", default=None, help="LLM 提供商：openai/glm/deepseek/qwen/ollama")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--api-base", default=None)
    parser.add_argument("--text-model", default=None, help="文本模型，例如 glm-4.7-flash")
    parser.add_argument("--vision-model", default=None, help="视觉模型，例如 glm-4.6v-flashx")
    parser.add_argument("--model", default=None, help="兼容参数，等价于 --text-model")
    parser.add_argument("--vision", action="store_true", help="启用视觉增强")
    parser.add_argument("--thinking", action="store_true", help="启用 GLM thinking")
    parser.add_argument("--cleanup", choices=["always"], default="always", help="清理策略，当前仅支持 always")

    parser.add_argument("--transcriber", default=None)
    parser.add_argument("--whisper-model", default=None)
    parser.add_argument("--device", default=None)
    parser.add_argument("--max-screenshots", type=int, default=None)
    parser.add_argument("--print-markdown", action="store_true", help="在终端打印完整 Markdown 内容")
    parser.add_argument("--pause", action="store_true", help="执行完成后等待 Enter 再退出（交互模式）")
    parser.add_argument("--show-config", action="store_true", help="仅打印生效配置并退出")

    # 兼容旧参数（默认忽略策略）
    parser.add_argument("--cleanup-audio", action="store_true", help="已废弃：统一由 --cleanup 控制")
    parser.add_argument("--keep-video", action="store_true", help="已废弃：统一由 --cleanup 控制")

    parser.add_argument("--extras", default=None, help="附加提示词")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    app_config = AppConfig.from_sources(
        provider=args.provider,
        api_key=args.api_key,
        api_base=args.api_base,
        text_model=args.text_model,
        model_compat=args.model,
        vision_model=args.vision_model,
        enable_vision=args.vision,
        enable_thinking=args.thinking,
        output_dir=args.output,
        cache_dir=args.cache,
        cookies_file=args.cookies,
        assets_dir_name=args.assets_dir_name,
        note_subdir=args.note_subdir,
        transcriber_type=args.transcriber,
        whisper_model=args.whisper_model,
        device=args.device,
        max_screenshots=args.max_screenshots,
        cleanup_policy=args.cleanup,
    )

    logger.info("有效配置: %s", app_config.cli_summary())
    if not args.output and not os.getenv("OUTPUT_DIR"):
        logger.warning(
            "未显式配置 OUTPUT_DIR，当前使用默认输出目录: %s。"
            "建议在 .env 中设置 OUTPUT_DIR，避免写到非预期位置。",
            app_config.paths.output_dir,
        )
    if args.show_config:
        print(app_config.cli_summary())
        return 0

    config = NoteGeneratorConfig(
        output_dir=str(app_config.paths.output_dir),
        cache_dir=str(app_config.paths.cache_dir),
        cookies_file=app_config.paths.cookies_file,
        assets_dir_name=app_config.paths.assets_dir_name,
        note_subdir=app_config.paths.note_subdir,
        transcriber_type=app_config.transcriber_type,
        whisper_model=app_config.whisper_model,
        device=app_config.device,
        llm_provider=app_config.llm.provider,
        api_key=app_config.llm.api_key,
        api_base=app_config.llm.base_url,
        text_model=app_config.llm.text_model,
        vision_model=app_config.llm.vision_model,
        enable_vision=app_config.pipeline.enable_vision,
        enable_thinking=app_config.llm.enable_thinking,
        cleanup_policy=app_config.pipeline.cleanup_policy,
        max_screenshots=app_config.pipeline.max_screenshots,
    )

    generator = NoteGenerator(config)
    try:
        result = generator.generate(
            video_url=args.video_url,
            platform=args.platform,
            output_format=args.format,
            style=args.style,
            extras=args.extras,
            obsidian_dir=str(app_config.paths.output_dir),
        )
    except Exception as exc:
        logger.error("执行失败: %s", exc)
        return 1

    output_path = result.output_path or "<unknown>"
    print("=" * 60)
    print("笔记生成完成")
    print("=" * 60)
    print(f"输出路径: {output_path}")
    print(f"笔记长度: {len(result.markdown)} 字符")

    if args.print_markdown:
        print("-" * 60)
        print(result.markdown)

    if args.pause:
        try:
            input("\n按 Enter 键退出...")
        except EOFError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
