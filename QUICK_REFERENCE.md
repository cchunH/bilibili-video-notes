# QUICK REFERENCE

## 快速开始

```bash
pip install -r requirements.txt
cp .env.example .env
python main.py "https://www.bilibili.com/video/BVxxxx"
```

## 常用命令组合

```bash
# 仅文本笔记
python main.py "<url>" --format link summary

# 图文笔记（含截图）
python main.py "<url>" --format link screenshot toc summary --vision

# 指定输出目录（跨平台）
python main.py "<url>" --output "/path/to/notes"
python main.py "<url>" --output "D:/Notes"

# 附件目录名与笔记子目录（更灵活）
python main.py "<url>" --assets-dir-name "attachments" --note-subdir "courses/bilibili"

# 终端打印完整 Markdown
python main.py "<url>" --print-markdown

# 执行完停留（交互模式）
python main.py "<url>" --pause

# 先看生效配置，避免写到错误目录
python main.py "<url>" --show-config

# 自动化执行（跳过交互确认）
python main.py "<url>" --yes

# 分级确认策略
python main.py "<url>" --confirm-level strict
python main.py "<url>" --confirm-level soft
python main.py "<url>" --confirm-level off
```

## 关键环境变量

```env
LLM_PROVIDER=glm
GLM_API_KEY=your_glm_api_key_here
LLM_TEXT_MODEL=glm-4.7-flash
LLM_VISION_MODEL=glm-4.6v-flashx
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4
OUTPUT_DIR=notes
CACHE_DIR=cache
ASSETS_DIR_NAME=assets
NOTE_SUBDIR=
ENABLE_VISION=false
CLEANUP_POLICY=always
BILI_PROXY_MODE=auto
```

## 路径配置建议

- `OUTPUT_DIR`：笔记根目录（Obsidian 建议指向 vault 内某个文件夹）。
- `NOTE_SUBDIR`：在 `OUTPUT_DIR` 下再分层，如 `courses/bilibili`。
- `ASSETS_DIR_NAME`：附件根目录名，默认 `assets`，可改为 `attachments`。
- `--output/--cache/--cookies` 优先级高于环境变量。
- Windows 与 Linux 都支持；在 WSL 下 `D:/Notes` 会自动映射为 `/mnt/d/Notes`。
- 若 `.env` 未配置 `OUTPUT_DIR`，且本机存在 `D:/Notes`，会优先使用该目录。

## 确认分级

- `strict`：每次执行前都要求确认（默认，推荐）。
- `soft`：仅当检测到关键变更（CLI 覆盖/新写入 .env）时要求确认。
- `off`：跳过确认，仅用于自动化流水线。

## 网络与代理速查

- 开启代理后 B 站 `412`：优先设置 `BILI_PROXY_MODE=direct` 测试直连。
- 需要走代理访问模型：配置 `HTTPS_PROXY/HTTP_PROXY`，下载链路与模型链路分开排查。
- Clash 场景建议：给 `bilibili.com` 配 `DIRECT` 规则，模型 API 可继续走代理。

## 常见问题

- `ffmpeg not found`：安装 ffmpeg 并加入 PATH。
- `字幕获取失败`：会自动 fallback 到 whisper 转写。
- `模型超时/失败`：检查 `GLM_API_KEY`、`LLM_BASE_URL`、代理是否可达。
- 没有截图：确认包含 `--format screenshot`，且视频下载成功。
- 运行前会要求配置确认；如需无交互运行，请显式加 `--yes`。
- `.env` 只剩少量键：运行时会自动按 `.env.example` 补齐缺失键（不覆盖已有值）。
