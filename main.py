#!/usr/bin/env python3
"""Bilibili Video Notes CLI entrypoint."""

from __future__ import annotations

import argparse
import shutil
import getpass
import logging
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

scripts_dir = Path(__file__).parent / "scripts"
sys.path.insert(0, str(scripts_dir))

from config import AppConfig
from note_generator import NoteGenerator, NoteGeneratorConfig


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


PROVIDER_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "glm": "GLM_API_KEY",
    "zhipu": "ZHIPU_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "qwen": "QWEN_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
}


class ConfigWorkflowError(RuntimeError):
    def __init__(self, title: str, details: List[str], exit_code: int = 2):
        super().__init__(title)
        self.title = title
        self.details = details
        self.exit_code = exit_code


class PromptRequirement(NamedTuple):
    env_key: str
    label: str
    default: Optional[str]
    secret: bool = False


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
    parser.add_argument("--yes", action="store_true", help="跳过执行前确认（自动化场景）")
    parser.add_argument(
        "--confirm-level",
        choices=["strict", "soft", "off"],
        default=os.getenv("CONFIRM_LEVEL", "strict"),
        help="执行前确认等级：strict(每次确认)/soft(有变更才确认)/off(不确认)",
    )

    # 兼容旧参数（默认忽略策略）
    parser.add_argument("--cleanup-audio", action="store_true", help="已废弃：统一由 --cleanup 控制")
    parser.add_argument("--keep-video", action="store_true", help="已废弃：统一由 --cleanup 控制")

    parser.add_argument("--extras", default=None, help="附加提示词")
    return parser.parse_args()


def _is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _to_env_path(raw: str) -> str:
    value = (raw or "").strip().replace("\\", "/")
    match = re.match(r"^/mnt/([a-zA-Z])/(.*)$", value)
    if match:
        return f"{match.group(1).upper()}:/{match.group(2)}"
    return value


def _parse_env_map(lines: List[str]) -> Dict[str, str]:
    env_map: Dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        env_map[key] = value.strip()
    return env_map


def _bootstrap_env_file(env_path: Path, example_path: Path) -> None:
    """Ensure .env keeps a full baseline and won't collapse to a few keys."""
    if not example_path.exists():
        return

    example_lines = example_path.read_text(encoding="utf-8").splitlines()
    if not env_path.exists():
        shutil.copyfile(example_path, env_path)
        return

    env_lines = env_path.read_text(encoding="utf-8").splitlines()
    env_map = _parse_env_map(env_lines)

    missing_lines: List[str] = []
    for line in example_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if key not in env_map:
            missing_lines.append(line)

    if not missing_lines:
        return

    output = env_lines[:]
    output.append("")
    output.append("# Auto-added missing keys from .env.example")
    output.extend(missing_lines)
    env_path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")


def _upsert_env(path: Path, updates: Dict[str, str]) -> None:
    if not updates:
        return

    lines: List[str] = []
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()

    applied = set()
    output: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            output.append(line)
            continue
        key, _ = line.split("=", 1)
        key = key.strip()
        if key in updates:
            output.append(f"{key}={updates[key]}")
            applied.add(key)
        else:
            output.append(line)

    for key, value in updates.items():
        if key in applied:
            continue
        output.append(f"{key}={value}")

    path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")


def _required_missing_items(app_config: AppConfig) -> List[Tuple[str, str]]:
    missing: List[Tuple[str, str]] = []
    provider = app_config.llm.provider.lower()
    if provider != "ollama" and not app_config.llm.api_key:
        env_key = PROVIDER_KEY_ENV.get(provider, "LLM_API_KEY")
        missing.append((env_key, f"{provider} API Key"))
    return missing


def _prompt_value(label: str, default: Optional[str] = None, secret: bool = False) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        prompt = f"请输入 {label}{suffix}: "
        if secret:
            value = getpass.getpass(prompt)
        else:
            value = input(prompt)
        value = value.strip()
        if value:
            return value
        if default:
            return default
        print("该项必填，请重新输入。")


def _collect_prompt_requirements(args: argparse.Namespace, app_config: AppConfig) -> List[PromptRequirement]:
    requirements: List[PromptRequirement] = []

    for env_key, label in _required_missing_items(app_config):
        requirements.append(PromptRequirement(env_key=env_key, label=label, default=None, secret=True))

    if not args.output and not os.getenv("OUTPUT_DIR"):
        default_output = _to_env_path(str(app_config.paths.output_dir))
        requirements.append(
            PromptRequirement(
                env_key="OUTPUT_DIR",
                label="OUTPUT_DIR（笔记输出目录）",
                default=default_output,
                secret=False,
            )
        )
    if not args.cache and not os.getenv("CACHE_DIR"):
        default_cache = _to_env_path(str(app_config.paths.cache_dir))
        requirements.append(
            PromptRequirement(
                env_key="CACHE_DIR",
                label="CACHE_DIR（缓存目录）",
                default=default_cache,
                secret=False,
            )
        )
    if not args.cookies and not os.getenv("COOKIES_FILE"):
        default_cookie = "bilibili_cookies.txt" if Path("bilibili_cookies.txt").exists() else app_config.paths.cookies_file
        requirements.append(
            PromptRequirement(
                env_key="COOKIES_FILE",
                label="COOKIES_FILE（cookies 文件路径）",
                default=default_cookie,
                secret=False,
            )
        )

    return requirements


def _ensure_persistent_config(args: argparse.Namespace, app_config: AppConfig) -> Tuple[AppConfig, Dict[str, str]]:
    _bootstrap_env_file(Path(".env"), Path(".env.example"))
    env_updates: Dict[str, str] = {}
    requirements = _collect_prompt_requirements(args, app_config)

    if requirements and not _is_interactive():
        details = [
            f"- {item.env_key}: {item.label}{f' (建议: {item.default})' if item.default else ''}"
            for item in requirements
        ]
        details.append("请先在 .env 填写上述配置，或在交互终端运行以便引导填写。")
        raise ConfigWorkflowError("缺少必要配置，无法在非交互模式继续执行", details, exit_code=2)

    for item in requirements:
        value = _prompt_value(label=item.label, default=item.default, secret=item.secret)
        env_updates[item.env_key] = value

    if env_updates:
        env_path = Path(".env")
        _upsert_env(env_path, env_updates)
        for key, value in env_updates.items():
            os.environ[key] = value
        logger.info("已将配置写入 %s: %s", env_path, ", ".join(sorted(env_updates.keys())))

        refreshed = AppConfig.from_sources(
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
        return refreshed, env_updates

    return app_config, env_updates


def _print_config_error(exc: ConfigWorkflowError) -> None:
    print("=" * 60)
    print("配置检查未通过")
    print("=" * 60)
    print(exc.title)
    for detail in exc.details:
        print(detail)
    print("")
    print("可选操作：")
    print("1. 手动编辑 .env 后重试")
    print("2. 在交互终端直接运行，让程序引导填写")
    print("3. 仅查看当前配置：python main.py \"<url>\" --show-config")


def _print_show_config(app_config: AppConfig, args: argparse.Namespace) -> None:
    print("=" * 60)
    print("当前生效配置")
    print("=" * 60)
    print(app_config.cli_summary())
    missing = _collect_prompt_requirements(args, app_config)
    if missing:
        print("")
        print("缺失配置（执行前建议补充）：")
        for item in missing:
            default_part = f" (建议: {item.default})" if item.default else ""
            print(f"- {item.env_key}: {item.label}{default_part}")


def _print_run_confirmation(args: argparse.Namespace, app_config: AppConfig) -> None:
    print("=" * 60)
    print("执行前配置确认")
    print("=" * 60)
    print(f"视频链接: {args.video_url}")
    print(f"平台: {args.platform}")
    print(f"输出格式: {' '.join(args.format)}")
    print(f"LLM: {app_config.llm.provider} / {app_config.llm.text_model}")
    print(f"视觉模型: {app_config.llm.vision_model} (vision={app_config.pipeline.enable_vision})")
    print(f"输出目录: {app_config.paths.output_dir}")
    print(f"笔记子目录: {app_config.paths.note_subdir or '<none>'}")
    print(f"附件目录名: {app_config.paths.assets_dir_name}")
    print(f"缓存目录: {app_config.paths.cache_dir}")
    print(f"cookies: {app_config.paths.cookies_file}")
    print(f"清理策略: {app_config.pipeline.cleanup_policy}")


def _critical_cli_override(args: argparse.Namespace) -> bool:
    critical_values = [
        args.output,
        args.cache,
        args.cookies,
        args.assets_dir_name,
        args.note_subdir,
        args.provider,
        args.api_base,
        args.api_key,
        args.text_model,
        args.model,
        args.vision_model,
    ]
    return any(v is not None and str(v).strip() != "" for v in critical_values)


def _confirm_before_run(
    args: argparse.Namespace,
    app_config: AppConfig,
    env_updates: Dict[str, str],
) -> bool:
    confirm_level = (args.confirm_level or "strict").lower()

    if args.yes:
        logger.info("已通过 --yes 跳过交互确认。")
        return True

    if confirm_level == "off":
        logger.info("confirm-level=off，跳过执行前确认。")
        return True

    _print_run_confirmation(args, app_config)

    if confirm_level == "soft":
        need_confirm = bool(env_updates) or _critical_cli_override(args)
        if not need_confirm:
            logger.info("confirm-level=soft，未检测到关键变更，自动继续执行。")
            return True

    if not _is_interactive():
        logger.error(
            "当前非交互终端，无法进行执行前确认。请在交互终端运行，或显式使用 --yes / --confirm-level off。"
        )
        return False

    choice = input("确认以上配置并开始执行？[y/N]: ").strip().lower()
    return choice in {"y", "yes"}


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

    if args.show_config:
        _print_show_config(app_config, args)
        return 0

    try:
        app_config, env_updates = _ensure_persistent_config(args, app_config)
    except ConfigWorkflowError as exc:
        _print_config_error(exc)
        return exc.exit_code

    logger.info("有效配置: %s", app_config.cli_summary())

    if not _confirm_before_run(args, app_config, env_updates):
        print("已取消执行。")
        return 2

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
