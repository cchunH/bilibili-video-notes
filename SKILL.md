---
name: bilibili-video-notes
description: 从视频链接自动生成结构化学习笔记并写入 Obsidian。用于“下载/字幕或转写/知识点总结/可选截图/落盘清理”一体化任务。用户提到 B站课程、BV 链接、视频笔记自动化、Obsidian 输出、截图增强、412 下载问题、GLM 调用或转写失败排查时应触发。
---

# Bilibili Video Notes

## 触发条件

当请求满足以下任一项时使用本 skill：
- 需要把 B站视频自动整理为结构化学习笔记。
- 需要输出到 Obsidian（含附件目录策略）。
- 需要排查下载失败、412、代理冲突、字幕/转写/模型调用失败。
- 需要调优图文关系（截图时间点、章节语义映射、降级策略）。

## 目标

把“看课 + 记笔记”拆成可自动执行流水线：

`video url -> media download -> subtitle/transcribe -> summarize -> screenshot replace -> obsidian markdown`

核心原则：
- 保持学习心流，不手动记笔记。
- 任务结束自动清理大文件。
- 输出可回溯到原视频时间点。

## 现有实现（已重构）

### 当前入口

```bash
python main.py "https://www.bilibili.com/video/BVxxxx"
```

执行前防错检查（建议）：
1. 先跑 `python main.py "<url>" --show-config`，确认 `output/note_subdir/assets_dir` 是否符合预期。
2. 若未配置输出目录，优先读取 `.env` 中 `OUTPUT_DIR`；仍为空时才使用默认目录。
3. 不在命令行明文传 `--api-key`，优先使用 `.env`。
4. 生成完成后检查笔记中是否包含 `![](` 图片引用；若无引用应触发自动补全。
5. 执行前必须进行配置确认；缺失关键配置时应先询问并写入 `.env` 持久化后再执行。

常用参数：
```bash
python main.py "<url>" \
  --output "/path/to/obsidian/notes" \
  --provider glm \
  --api-key "$GLM_API_KEY" \
  --text-model glm-4.7-flash \
  --vision-model glm-4.6v-flashx \
  --vision \
  --format link screenshot toc summary
```

快速参数组合：
- 仅文本笔记：`python main.py "<url>" --format link summary`
- 图文笔记：`python main.py "<url>" --format link screenshot toc summary --vision`
- 输出到指定目录：`python main.py "<url>" --output "/path/to/notes"`
- 自定义附件目录与笔记子目录：`python main.py "<url>" --assets-dir-name attachments --note-subdir "courses/bilibili"`
- 仅查看摘要信息（不打印全文）：默认行为
- 需要终端打印全文：追加 `--print-markdown`
- 交互结束停留：追加 `--pause`
- 仅查看当前生效配置：追加 `--show-config`
- 自动化无交互场景：可显式传 `--yes` 跳过确认
- 分级确认策略：`--confirm-level strict|soft|off`（默认 `strict`）

### 核心模块

- `scripts/note_generator.py`: 任务编排（状态、降级、后处理、清理）。
- `scripts/config.py`: 配置归一化（CLI + 新旧环境变量兼容）。
- `scripts/llm_router.py`: 文本模型/视觉模型路由。
- `scripts/bilibili_downloader.py`: 下载音频/视频、字幕优先。
- `scripts/transcriber.py`: 无字幕时 fallback 转写。
- `scripts/llm_provider.py`: OpenAI 兼容 API 适配层。
- `scripts/video_processor.py`: 时间戳截图。
- `scripts/note_helper.py`: 时间链接与截图标记处理。

## 从 BiliNote 可借鉴的设计

优先借鉴这些“结构能力”而非 UI/数据库实现：
- 工厂化组件选择：下载器、转写器、模型提供者解耦。
- 明确任务状态流：`parsing/downloading/transcribing/summarizing/saving/success|failed`。
- 字幕优先策略：优先平台字幕，失败再本地或云端转写。
- 失败可降级：截图失败不阻断主笔记产出。

## MCP + Skill 解耦方案

把“单体脚本”拆成可替换节点：
- Downloader Node: 本地脚本或 Downloader MCP。
- Transcript Node: 本地 Whisper 或 ASR MCP。
- Vision Node: 本地 ffmpeg 抽帧 + 多模态模型。
- Summarizer Node: OpenAI 兼容模型或 LLM MCP。
- Sink Node: 本地文件写入或 Obsidian MCP。

接口约定建议：
- 输入：`{url, platform, obsidian_dir, style, formats, provider_config}`
- 中间产物：`AudioMeta`, `TranscriptResult`, `screenshot_index`
- 输出：`{markdown_path, assets_dir, status_path}`

更多细化见：
- `references/runtime-playbook.md`
- `references/output-quality-checklist.md`
- `QUICK_REFERENCE.md`（常用命令与参数速查）
- 仅按需读取 `references/` 执行参考；`docs/` 仅用于开发设计，不作为默认执行输入。

## References 使用指南

- 需要决定“先文本后截图、失败如何降级、网络/字幕策略”时，读取 `references/runtime-playbook.md`。
- 需要在生成后做快速质检（结构、图文、链接、落盘）时，读取 `references/output-quality-checklist.md`。
- 若请求只涉及局部代码改动且不涉及运行策略，可不读取 `references/`。
- `docs/` 中的设计稿、调研稿仅在用户明确要求设计讨论时读取。

## Assets 使用说明

- `assets/obsidian_template.md` 为 Obsidian 输出模板参考（用于结构与样式约束）。
- 默认流程不直接复制该文件；按需将其中结构规则映射到 `prompt_builder` 或后处理逻辑。
- 若用户要求定制最终成品样式，先参考该模板再调整输出。

## 环境要求

- Python 3.10+
- 依赖：见 `requirements.txt`
- 系统可用 `ffmpeg`（必须在 PATH）

安装示例：
```bash
pip install -r requirements.txt
```

环境变量模板：

```bash
cp .env.example .env
```

关键路径配置：
- `OUTPUT_DIR`：笔记输出根目录
- `NOTE_SUBDIR`：笔记子目录（相对 `OUTPUT_DIR`）
- `ASSETS_DIR_NAME`：截图附件根目录名（默认 `assets`）

## 可靠性规则

- 禁止在代码硬编码 API Key/代理/输出目录。
- 下载失败要给出可操作错误信息。
- 截图步骤必须可降级，不能阻断笔记产出。
- 写 Obsidian 前必须确保目录存在且文件名安全。
- 默认执行 `cleanup=always`，任务成功和失败都会清理临时媒体文件。
- 代理策略可配：`BILI_FORCE_DIRECT=true/false`，避免硬编码网络路径。

## 故障排查

- `ffmpeg not found`：安装 ffmpeg 并加入 PATH。
- `字幕获取失败`：会自动 fallback 到转写。
- `模型请求超时`：检查 `LLM_BASE_URL`、代理、模型名。
- `Obsidian 未生成文件`：检查 `--output` 路径权限。
