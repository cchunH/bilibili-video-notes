#!/usr/bin/env python3
"""
视频帧处理工具
支持智能抽帧、网格拼接、Base64 编码
参考 BiliNote 的 video_reader.py
"""

import os
import re
import subprocess
import base64
from pathlib import Path
from typing import List, Optional, Tuple
from system_tools import resolve_ffmpeg

try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class ScreenshotError(RuntimeError):
    """Raised when screenshot generation fails."""


class VideoFrameExtractor:
    """视频帧提取器"""

    def __init__(
        self,
        video_path: str,
        output_dir: str = None,
        frame_interval: int = 30,       # 每 N 秒截一帧
        max_frames: int = 20,           # 最大帧数
        quality: int = 2,               # FFmpeg 质量 (1-31, 越小越好)
        scale: str = "1280:720"         # 分辨率
    ):
        self.video_path = Path(video_path)
        self.output_dir = Path(output_dir) if output_dir else self.video_path.parent / "frames"
        self.frame_interval = frame_interval
        self.max_frames = max_frames
        self.quality = quality
        self.scale = scale

    def get_video_duration(self) -> float:
        """获取视频时长（秒）"""
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(self.video_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return float(result.stdout.strip())

    def extract_frames_at_timestamps(
        self,
        timestamps: List[int]
    ) -> List[str]:
        """
        在指定时间点提取帧

        :param timestamps: 时间戳列表（秒）
        :return: 图片路径列表
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        image_paths = []

        for idx, ts in enumerate(timestamps):
            filename = f"frame_{idx:04d}_{ts:06d}.jpg"
            output_path = self.output_dir / filename

            cmd = [
                "ffmpeg", "-y",
                "-ss", str(ts),
                "-i", str(self.video_path),
                "-vf", f"scale={self.scale}",
                "-frames:v", "1",
                "-q:v", str(self.quality),
                str(output_path)
            ]

            result = subprocess.run(cmd, capture_output=True)
            if result.returncode == 0 and output_path.exists():
                image_paths.append(str(output_path))

        return image_paths

    def extract_frames_interval(self) -> List[str]:
        """
        按固定间隔提取帧

        :return: 图片路径列表
        """
        duration = self.get_video_duration()
        timestamps = [
            i * self.frame_interval
            for i in range(int(duration // self.frame_interval) + 1)
        ][:self.max_frames]

        return self.extract_frames_at_timestamps(timestamps)

    def extract_smart_frames(
        self,
        transcript_segments: list,
        keywords: List[str] = None
    ) -> List[str]:
        """
        智能抽帧：根据转录内容关键词决定截图时机

        :param transcript_segments: 转录段落列表
        :param keywords: 触发关键词
        :return: 图片路径列表
        """
        if keywords is None:
            keywords = [
                # 代码相关
                "代码", "函数", "变量", "实现", "示例",
                # 结构相关
                "流程", "步骤", "框架", "架构", "图",
                # 强调相关
                "重点", "注意", "关键", "核心", "技巧",
                # 节点相关
                "首先", "然后", "最后", "接下来", "总结"
            ]

        timestamps = set()

        for seg in transcript_segments:
            text = seg.text if hasattr(seg, 'text') else seg.get('text', '')

            # 检查是否包含关键词
            if any(kw in text for kw in keywords):
                # 在句子开始后 1 秒截图
                start = seg.start if hasattr(seg, 'start') else seg.get('start', 0)
                timestamps.add(int(start + 1))

        # 如果没有关键词匹配，使用固定间隔
        if not timestamps:
            return self.extract_frames_interval()

        # 排序并限制数量
        timestamps = sorted(timestamps)[:self.max_frames]
        return self.extract_frames_at_timestamps(timestamps)


class VideoGridComposer:
    """视频帧网格拼接器"""

    def __init__(
        self,
        grid_size: Tuple[int, int] = (3, 3),      # 网格大小
        unit_width: int = 640,                    # 单元宽度
        unit_height: int = 360,                   # 单元高度
        font_path: str = None,
        quality: int = 90
    ):
        self.grid_size = grid_size
        self.unit_width = unit_width
        self.unit_height = unit_height
        self.font_path = font_path
        self.quality = quality

    def _extract_time_from_filename(self, filename: str) -> int:
        """从文件名提取时间戳"""
        match = re.search(r"frame_\d{4}_(\d{6})\.jpg", filename)
        if match:
            seconds = int(match.group(1))
            return seconds
        return 0

    def _format_time(self, seconds: int) -> str:
        """格式化时间"""
        mm = seconds // 60
        ss = seconds % 60
        return f"{mm:02d}:{ss:02d}"

    def compose_grid(
        self,
        image_paths: List[str],
        output_path: str
    ) -> str:
        """
        将多张图片拼接成网格

        :param image_paths: 图片路径列表
        :param output_path: 输出路径
        :return: 输出图片路径
        """
        if not PIL_AVAILABLE:
            raise ImportError("需要安装 Pillow: pip install Pillow")

        cols, rows = self.grid_size
        group_size = cols * rows

        # 过滤不足的图片
        if len(image_paths) < group_size:
            raise ValueError(f"图片数量不足: 需要 {group_size}，实际 {len(image_paths)}")

        # 排序图片
        sorted_paths = sorted(image_paths, key=lambda p: self._extract_time_from_filename(os.path.basename(p)))
        selected_paths = sorted_paths[:group_size]

        # 加载字体
        font = None
        if self.font_path and os.path.exists(self.font_path):
            font = ImageFont.truetype(self.font_path, 24)

        # 创建网格
        grid_img = Image.new(
            "RGB",
            (self.unit_width * cols, self.unit_height * rows),
            (255, 255, 255)
        )

        for i, path in enumerate(selected_paths):
            img = Image.open(path).convert("RGB")
            img = img.resize((self.unit_width, self.unit_height), Image.Resampling.LANCZOS)

            # 添加时间戳
            timestamp = self._extract_time_from_filename(os.path.basename(path))
            time_text = self._format_time(timestamp)

            draw = ImageDraw.Draw(img)
            if font:
                draw.text((10, 10), time_text, fill="yellow", font=font, stroke_width=1, stroke_fill="black")
            else:
                draw.text((10, 10), time_text, fill="yellow")

            # 粘贴到网格
            x = (i % cols) * self.unit_width
            y = (i // cols) * self.unit_height
            grid_img.paste(img, (x, y))

        # 保存
        grid_img.save(output_path, quality=self.quality)
        return output_path

    def compose_multiple_grids(
        self,
        image_paths: List[str],
        output_dir: str
    ) -> List[str]:
        """
        将图片分组拼接成多个网格

        :param image_paths: 图片路径列表
        :param output_dir: 输出目录
        :return: 网格图片路径列表
        """
        cols, rows = self.grid_size
        group_size = cols * rows

        # 分组
        groups = [
            image_paths[i:i + group_size]
            for i in range(0, len(image_paths), group_size)
        ]

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        grid_paths = []
        for idx, group in enumerate(groups, start=1):
            if len(group) < group_size:
                continue

            output_path = output_dir / f"grid_{idx}.jpg"
            try:
                self.compose_grid(group, str(output_path))
                grid_paths.append(str(output_path))
            except Exception as e:
                print(f"拼接网格 {idx} 失败: {e}")

        return grid_paths


def encode_image_to_base64(image_path: str) -> str:
    """
    将图片编码为 Base64 数据 URL

    :param image_path: 图片路径
    :return: data:image/jpeg;base64,... 格式的字符串
    """
    with open(image_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")
    return f"data:image/jpeg;base64,{encoded}"


def encode_images_to_base64(image_paths: List[str]) -> List[str]:
    """
    批量编码图片为 Base64

    :param image_paths: 图片路径列表
    :return: Base64 数据 URL 列表
    """
    return [encode_image_to_base64(p) for p in image_paths]


def generate_screenshot(
    video_path: str,
    output_dir: str,
    timestamp: int,
    index: int,
    scale: str = "1280:720",
    quality: int = 2,
    output_name: Optional[str] = None,
    image_format: str = "jpg",
) -> str:
    """
    在指定时间点生成截图

    :param video_path: 视频路径
    :param output_dir: 输出目录
    :param timestamp: 时间戳（秒）
    :param index: 序号
    :param scale: 分辨率
    :param quality: 质量 (1-31)
    :return: 截图路径
    """
    ffmpeg_cmd = resolve_ffmpeg()
    if not ffmpeg_cmd:
        raise ScreenshotError("找不到 ffmpeg，请先安装并加入 PATH 或设置 FFMPEG_BIN")

    source = Path(video_path)
    if not source.exists():
        raise ScreenshotError(f"视频文件不存在: {video_path}")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ext = image_format.lower().lstrip(".") or "jpg"
    if output_name:
        filename = output_name
    else:
        filename = f"screenshot_{index:04d}_{timestamp:06d}.{ext}"

    output_path = output_dir / filename

    cmd = [
        ffmpeg_cmd, "-y",
        "-ss", str(timestamp),
        "-i", video_path,
        "-vf", f"scale={scale}",
        "-frames:v", "1",
    ]
    # JPEG 支持 q:v；PNG 忽略此参数
    if output_path.suffix.lower() in {".jpg", ".jpeg"}:
        cmd.extend(["-q:v", str(quality)])
    cmd.append(str(output_path))

    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        stderr = ""
        if result.stderr:
            try:
                stderr = result.stderr.decode("utf-8", errors="ignore").strip()
            except Exception:
                stderr = str(result.stderr)
        raise ScreenshotError(f"ffmpeg 截图失败: {stderr}")

    if output_path.exists():
        return str(output_path)

    raise ScreenshotError(f"截图生成失败: {output_path}")
