#!/usr/bin/env python3
"""轻量烟雾测试：仅检查核心模块是否可导入。"""

import sys
from pathlib import Path

scripts_dir = Path(__file__).parent / "scripts"
sys.path.insert(0, str(scripts_dir))

from note_generator import NoteGeneratorConfig


def main() -> int:
    config = NoteGeneratorConfig(output_dir="notes", cache_dir="cache")
    print("imports ok")
    print(f"provider={config.llm_provider}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
