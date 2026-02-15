# API 与命令使用说明（当前实现）

## 1. CLI 基本用法

```bash
python main.py "<video_url>" [options]
```

常用参数：

- `--output <path>`：Obsidian 输出目录。
- `--cache <path>`：缓存目录。
- `--format ...`：`link screenshot toc summary`（可组合）。
- `--style <name>`：`detailed|minimal|academic|tutorial|business|meeting_minutes`。
- `--text-model <model>`：文本模型，默认 `glm-4.7-flash`。
- `--vision-model <model>`：视觉模型，默认 `glm-4.6v-flashx`。
- `--vision`：启用视觉增强（会尝试传图给视觉模型）。
- `--cleanup always`：任务结束总是清理媒体文件。
- `--max-screenshots <N>`：截图上限。

示例：

```bash
python main.py "https://www.bilibili.com/video/BVxxxx" \
  --format summary screenshot \
  --output "D:/Notes" \
  --max-screenshots 6 \
  --cleanup always
```

## 2. 环境变量与优先级

优先级：`CLI 参数 > 新键 > 旧键兼容 > 默认值`

### 2.1 LLM

- `LLM_PROVIDER`（默认 `glm`）
- `LLM_API_KEY`（或 `GLM_API_KEY`）
- `LLM_BASE_URL`（兼容 `BASE_URL`）
- `LLM_TEXT_MODEL`（兼容 `LLM_MODEL` / `MODEL_NAME`）
- `LLM_VISION_MODEL`

### 2.2 路径

- `OUTPUT_DIR`
- `CACHE_DIR`
- `COOKIES_FILE`

### 2.3 转写

- `TRANSCRIBER_TYPE`（默认 `fast-whisper`）
- `WHISPER_MODEL`（默认 `base`）
- `WHISPER_DEVICE`（默认 `auto`）

### 2.4 网络（B站下载）

- `BILI_PROXY_MODE=auto|direct|proxy`
- `BILI_PROXY_URL=http://host:port`
- `BILI_FORCE_DIRECT=true|false`（旧键兼容）
- `BILI_DISABLE_COOKIES=true|false`

## 3. 典型调用场景

### 3.1 纯文本稳定模式（推荐首测）

```bash
python main.py "<url>" --format summary --output "D:/Notes" --cleanup always
```

### 3.2 文本 + 截图模式

```bash
python main.py "<url>" --format summary screenshot --max-screenshots 4 --output "D:/Notes"
```

### 3.3 视觉模型增强

```bash
python main.py "<url>" --format summary screenshot --vision \
  --text-model glm-4.7-flash --vision-model glm-4.6v-flashx
```

## 4. 输出约定

- 笔记：`<output>/<noteFileName>.md`
- 截图：`<output>/assets/<noteFileName>/file-*.png`
- 图片链接：`![](<assets/<noteFileName>/<file>.png>)`

## 5. 故障排查速查

### 5.1 B站 412
- 检查 Clash 规则是否将 B站域名设为 `DIRECT`。
- 尝试 `BILI_PROXY_MODE=direct` 或刷新 cookies。

### 5.2 无字幕
- 这是常见情况，会 fallback 到 Whisper。
- 若失败，安装依赖：`faster-whisper modelscope`。

### 5.3 ffmpeg 相关错误
- 确认 `ffmpeg` 在 PATH，或设置 `FFMPEG_BIN`。

### 5.4 Obsidian 图片不显示
- 确认使用 `![](<assets/...>)` 格式。
- 检查 `assets/<noteFileName>/` 下对应文件是否存在。
