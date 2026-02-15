#!/usr/bin/env python3
"""
数据模型定义
参考 BiliNote 的数据结构
"""

from dataclasses import dataclass, asdict
from typing import List, Optional, Union
from pathlib import Path
import json


@dataclass
class TranscriptSegment:
    """转录段落"""
    start: float           # 开始时间（秒）
    end: float             # 结束时间（秒）
    text: str              # 该段文字

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'TranscriptSegment':
        return cls(**data)


@dataclass
class TranscriptResult:
    """转录结果"""
    language: Optional[str]                    # 检测语言
    full_text: str                             # 完整文本
    segments: List[TranscriptSegment]          # 分段列表
    duration: Optional[float] = None           # 总时长
    raw: Optional[dict] = None                 # 原始数据

    def to_dict(self) -> dict:
        data = asdict(self)
        data['segments'] = [s.to_dict() if hasattr(s, 'to_dict') else s for s in self.segments]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'TranscriptResult':
        segments = [TranscriptSegment.from_dict(s) if isinstance(s, dict) else s for s in data.get('segments', [])]
        return cls(
            language=data.get('language'),
            full_text=data.get('full_text', ''),
            segments=segments,
            duration=data.get('duration'),
            raw=data.get('raw')
        )

    def save(self, path: Union[str, Path]):
        """保存到 JSON 文件"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: Union[str, Path]) -> 'TranscriptResult':
        """从 JSON 文件加载"""
        with open(path, 'r', encoding='utf-8') as f:
            return cls.from_dict(json.load(f))


@dataclass
class AudioMeta:
    """音频/视频元信息"""
    video_id: str                              # 视频 ID
    title: str                                 # 标题
    duration: float                            # 时长（秒）
    platform: str                              # 平台
    file_path: str                             # 本地文件路径
    cover_url: Optional[str] = None            # 封面 URL
    video_path: Optional[str] = None           # 视频文件路径
    raw_info: Optional[dict] = None            # 原始信息

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'AudioMeta':
        return cls(**data)


@dataclass
class GPTSource:
    """GPT 输入数据"""
    title: str
    segments: List[TranscriptSegment]
    tags: List[str] = None
    screenshot: bool = False
    link: bool = False
    style: Optional[str] = None
    extras: Optional[str] = None
    output_format: List[str] = None
    video_img_urls: List[str] = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.output_format is None:
            self.output_format = []
        if self.video_img_urls is None:
            self.video_img_urls = []


@dataclass
class NoteResult:
    """笔记生成结果"""
    markdown: str                              # 生成的 Markdown
    transcript: TranscriptResult               # 转录结果
    audio_meta: AudioMeta                      # 音频元信息
    output_path: Optional[str] = None          # 输出文件路径

    def to_dict(self) -> dict:
        return {
            'markdown': self.markdown,
            'transcript': self.transcript.to_dict(),
            'audio_meta': self.audio_meta.to_dict(),
            'output_path': self.output_path,
        }


@dataclass
class TaskStatus:
    """任务状态"""
    task_id: str
    status: str                                # pending, downloading, transcribing, summarizing, success, failed
    message: Optional[str] = None
    progress: Optional[float] = None           # 0.0 - 1.0

    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: Union[str, Path]):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
