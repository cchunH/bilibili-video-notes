# FFmpeg 和 yt-dlp 使用指南

## FFmpeg 快速参考

### 截取视频帧

```bash
# 从指定时间点截取一帧
ffmpeg -ss 00:01:30 -i video.mp4 -frames:v 1 frame.jpg

# 720p 高清截图
ffmpeg -ss 00:01:30 -i video.mp4 -vf "scale=1280:720" -frames:v 1 frame.jpg

# 1080p 高清截图
ffmpeg -ss 00:01:30 -i video.mp4 -vf "scale=1920:1080" -frames:v 1 frame.jpg

# 每隔 30 秒截取一帧
ffmpeg -i video.mp4 -vf "fps=1/30" frames/frame_%04d.jpg

# 每隔 1 分钟截取一帧
ffmpeg -i video.mp4 -vf "fps=1/60" frames/frame_%04d.jpg
```

### 提取音频

```bash
# 提取音频并转为 MP3
ffmpeg -i video.mp4 -vn -acodec libmp3lame -q:a 2 audio.mp3

# 提取音频并转为 AAC
ffmpeg -i video.mp4 -vn -acodec aac audio.m4a

# 只提取前 10 分钟的音频
ffmpeg -i video.mp4 -t 600 -vn -acodec libmp3lame -q:a 2 audio.mp3
```

### 视频转音频

```bash
# 转换为纯音频
ffmpeg -i video.mp4 -vn audio.wav

# 使用 FFmpeg 直接做 ASR (配合 Whisper)
ffmpeg -i video.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 audio.wav
```

### 批量处理

```bash
# 批量截帧
for i in {1..100}; do
    ffmpeg -ss $(($i * 30)) -i video.mp4 -frames:v 1 frame_$i.jpg
done

# 使用 pattern 模式 (ffmpeg >= 3.0)
ffmpeg -i video.mp4 -vf "fps=1/30" frames/frame_%04d.jpg
```

## yt-dlp 快速参考

### 基础下载

```bash
# 下载视频
yt-dlp "https://www.bilibili.com/video/BVxxxxx"

# 下载指定格式
yt-dlp -f "bestvideo+bestaudio" "https://www.bilibili.com/video/BVxxxxx"

# 合并音频视频
yt-dlp -f "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best" "URL"
```

### B站特定配置

```bash
# 使用浏览器 cookies (推荐)
yt-dlp --cookies-from-browser chrome "https://www.bilibili.com/video/BVxxxxx"

# 使用自定义 cookies 文件
yt-dlp --cookies cookies.txt "https://www.bilibili.com/video/BVxxxxx"

# 下载 1080p
yt-dlp -f "bestvideo[height<=1080]+bestaudio/best[height<=1080]" "URL"

# 下载字幕
yt-dlp --write-subs "https://www.bilibili.com/video/BVxxxxx"
yt-dlp --write-auto-subs --sub-lang zh-Hans "URL"
```

### B站 4K 下载 (需要 SESSDATA)

```bash
# 配置 B站 Cookie
export BILI_SESSDATA="your_sessdata_here"

# 或在配置文件中设置
yt-dlp --cookies-from-browser chrome "URL"
yt-dlp --cookies cookies.txt "URL"

# 下载 4K
yt-dlp -f "bestvideo[height<=2160]+bestaudio/best[height<=2160]" "URL"

# 下载高质量混合
yt-dlp -f "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]" "URL"
```

### 视频信息查看

```bash
# 查看视频信息
yt-dlp --dump-json "URL"

# 列出所有可用格式
yt-dlp -F "URL"

# 测试下载速度
yt-dlp -f "best" --simulate "URL"
```

### 高级选项

```bash
# 自定义输出格式
yt-dlp -o "downloads/%(title)s.%(ext)s" "URL"

# 自定义文件名模板
yt-dlp -o "video/%(upload_date)s - %(title)s [%(id)s].%(ext)s" "URL"

# 只下载音频
yt-dlp -x --audio-format mp3 "URL"

# 下载后删除原始视频
yt-dlp --keep-video "URL"

# 转换为 mp3
yt-dlp -x --audio-format mp3 --audio-quality 0 "URL"
```

### B站 URL 特殊处理

```bash
# BV 号
yt-dlp "https://www.bilibili.com/video/BV1xx411c7mD"

# av 号
yt-dlp "https://www.bilibili.com/video/av12345678"

# 视频链接
yt-dlp "https://b23.tv/xxxxx"

# 播放列表
yt-dlp "https://www.bilibili.com/bangumi/play/ep123456"

# 分P视频 (默认下载所有)
yt-dlp "https://www.bilibili.com/video/BVxxxxx?p=1"
```

## 配置文件 (yt-dlp.conf)

```ini
# ~/.config/yt-dlp/yt-dlp.conf

[general]
quiet = false
verbose = false

[bilibili]
cookiefile = ~/.config/yt-dlp/cookies.txt
# 或者
cookies-from-browser = chrome

[extractor]
http_headers =
  User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36
  Accept: */*

[download]
wrap_playlist = true
merge_output_format = mp4
```

## 常见问题

### Q: 为什么下载速度慢？
A: 检查 SESSDATA 是否正确，尝试使用 CDN 镜像源：
```bash
yt-dlp --referer "https://www.bilibili.com" "URL"
```

### Q: 如何下载带字幕的视频？
A:
```bash
# 下载视频和字幕
yt-dlp --write-subs --write-auto-subs --sub-lang zh-Hans "URL"

# 合并字幕到视频
yt-dlp --write-subs --sub-lang zh-Hans --merge-output-format mkv "URL"
```

### Q: 下载后如何清理临时文件？
A:
```bash
# yt-dlp 默认保留视频文件，添加参数删除
yt-dlp --keep-video false "URL"
```

### Q: 如何处理 403 Forbidden 错误？
A: 添加请求头：
```bash
yt-dlp --add-header "Referer:https://www.bilibili.com" "URL"
```
