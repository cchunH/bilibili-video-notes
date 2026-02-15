---
name: bilibili-video-notes
description: 从视频链接自动生成结构化学习笔记并写入 Obsidian。使用于需要“下载/字幕或转写/关键截图/AI总结/落盘清理”一体化流程的场景，支持 B 站为主并可扩展到其他平台，支持通过环境变量或参数配置 LLM API Key、模型和输出策略。
---

# Bilibili Video Notes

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

常用参数：
```bash
python main.py "<url>" \
  --output "D:/Obsidian/Notes" \
  --provider glm \
  --api-key "$GLM_API_KEY" \
  --text-model glm-4.7-flash \
  --vision-model glm-4.6v-flashx \
  --vision \
  --format link screenshot toc summary
```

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
- `references/bilinote-analysis.md`
- `references/mcp-options.md`

开发设计文档（不作为参考资料）见：
- `docs/redesign-plan.md`
- `docs/workflow.md`
- `docs/api_usage.md`
- `docs/prompt_templates.md`

## 环境要求

- Python 3.10+
- 依赖：`yt-dlp`, `openai`, `faster-whisper`, `Pillow`, `python-dotenv`
- 系统可用 `ffmpeg`（必须在 PATH）

安装示例：
```bash
pip install yt-dlp openai faster-whisper pillow python-dotenv modelscope
```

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
