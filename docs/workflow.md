# B站视频笔记工作流详解

## 前置准备

### 1. 安装依赖

```bash
# 安装 Python 依赖
pip install fast-whisper pydub ffmpeg-python yt-dlp

# 安装 FFmpeg (必须)
# Windows: 下载 https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip
# 添加到 PATH 环境变量
```

### 2. 配置 B站 Cookie

```bash
# 方法 1: yt-dlp 配置文件
mkdir -p ~/.config/yt-dlp
cat > ~/.config/yt-dlp/yt-dlp.conf << 'EOF'
cookies-from-browser: chrome
cookiefile: ~/.config/yt-dlp/cookies.txt
# 或者直接在环境变量中设置
export BILI_SESSDATA="your_sessdata_value"
EOF

# 方法 2: 从浏览器导出 cookies.txt
# Chrome: Settings -> Privacy and security -> Cookies -> See all cookies and site data
# 复制 "bilibili.com" 的 cookies.txt 到配置目录
```

## 工作流步骤

### Step 1: 下载视频

```bash
# 下载到当前目录
yt-dlp --cookies-from-browser chrome "https://www.bilibili.com/video/BVxxxxx"

# 下载到指定目录
yt-dlp --cookies-from-browser chrome -o "downloads/%(title)s.%(ext)s" "https://www.bilibili.com/video/BVxxxxx"

# 下载高清画质
yt-dlp -f "bestvideo[height<=1080]+bestaudio/best[height<=1080]" "https://www.bilibili.com/video/BVxxxxx"
```

### Step 2: 语音转录 (VAD 优化)

```python
# transcribe_with_vad.py
import json
from fast_whisper import WhisperModel

def transcribe_with_vad(video_path, output_json="transcript.json"):
    """VAD 优化转录，返回带时间戳的 JSON"""
    model = WhisperModel("base", device="cuda" if __import__('torch').cuda.is_available() else "cpu")

    segments, info = model.transcribe(
        video_path,
        vad_filter=True,           # 启用语音活动检测
        word_timestamps=True,      # 每个词的时间戳
        condition_on_previous_text=True,
        language="zh"              # 中文字幕
    )

    transcript_data = {
        "duration": info.duration,
        "language": info.language,
        "segments": []
    }

    for segment in segments:
        segment_info = {
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip(),
            "words": [{"word": w.word, "start": w.start, "end": w.end} for w in segment.words]
        }
        transcript_data["segments"].append(segment_info)

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(transcript_data, f, ensure_ascii=False, indent=2)

    return transcript_data

if __name__ == "__main__":
    transcribe_with_vad("video.mp4")
```

### Step 3: 智能抽帧

```python
# extract_frames_smart.py
import subprocess
import json

def extract_keyframes(video_path, transcript_path, output_dir="frames"):
    """根据转录内容智能抽帧"""
    import os
    os.makedirs(output_dir, exist_ok=True)

    with open(transcript_path, "r", encoding="utf-8") as f:
        transcript = json.load(f)

    # 关键词触发截图
    keywords = [
        # 代码相关
        "```", "function", "const", "let", "var", "import", "from",
        # 结构相关
        "→", "→→", "列表", "步骤", "流程",
        # 关键词
        "重点", "注意", "技巧", "总结"
    ]

    # FFmpeg 命令模板
    # 每个关键句后的 1-2 秒截图
    timestamps = set()
    for segment in transcript["segments"]:
        text = segment["text"]
        # 检查是否包含关键词
        if any(kw in text for kw in keywords):
            # 在句子开始后 0.5 秒截图
            timestamps.add(int(segment["start"] + 0.5))

    # 按时间戳排序
    timestamps = sorted(timestamps)

    # FFmpeg 抽帧命令
    for i, ts in enumerate(timestamps):
        output_file = f"{output_dir}/frame_{i:04d}_{ts:06d}.jpg"
        cmd = [
            "ffmpeg",
            "-ss", str(ts),
            "-i", video_path,
            "-vf", "scale=1280:720",  # 720p
            "-frames:v", "1",
            "-q:v", "2",              # 高质量
            "-y",  # 覆盖
            output_file
        ]
        subprocess.run(cmd, check=True, capture_output=True)

    return timestamps

if __name__ == "__main__":
    extract_keyframes("video.mp4", "transcript.json")
```

### Step 4: 生成 Obsidian 笔记

```markdown
# {{课程标题}}

> B站跳转: [视频链接](https://www.bilibili.com/video/BVxxxxx)

## 课时 {{章节号}}

### {{知识点标题}}

{{知识点内容摘要}}

> [视频跳转](https://www.bilibili.com/video/BVxxxxx?t={{秒数}})

![{{章节}}_{{知识点}}_{{帧号}}.jpg]

---

## {{知识点 2}}

{{内容摘要}}
```

## B站跳转链接格式

| 格式 | 说明 |
|------|------|
| `?t=秒数` | 跳转到指定秒数 |
| `?t=分:秒` | 跳转到指定分秒 |
| `#page=1` | 跳转到多P视频的第2页 |

示例：
- `https://www.bilibili.com/video/BV1xx411c7mD?t=125`
- `https://www.bilibili.com/video/BV1xx411c7mD?t=02:05`

## 配置优化

### VAD 检测参数

```python
model.transcribe(
    video_path,
    vad_filter=True,
    vad_parameters={"threshold": 0.5, "min_speech_duration_ms": 250},
    word_timestamps=True
)
```

### 截帧质量优化

```bash
# 使用 ffmpeg 参数控制质量
-vf "scale=1920:1080"       # 1080p
-frames:v 1                  # 只取一帧
-q:v 2                       # 高质量 (1-31, 越小越好)
-qmin 2 -qmax 2              # 严格限制质量
```

## 异步处理建议

使用 Python `asyncio` + `aiohttp` 实现队列处理：

```python
import asyncio
from queue import Queue

# 任务队列
task_queue = Queue()
completed_queue = Queue()

async def process_video():
    while not task_queue.empty():
        url = task_queue.get()
        try:
            result = await process_single_video(url)
            completed_queue.put(result)
        finally:
            task_queue.task_done()

# 当任务完成时写入 Obsidian
async def write_to_obsidian():
    while not completed_queue.empty():
        note = completed_queue.get()
        await write_obsidian_note(note)
```
