#!/usr/bin/env python3
"""
Whisper 转录器
支持 VAD 优化、GPU 加速、模型自动下载
参考 BiliNote 的 whisper.py
"""

import os
import logging
from typing import Optional
from pathlib import Path

# 解决 OpenMP 库冲突问题
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

from models import TranscriptResult, TranscriptSegment

logger = logging.getLogger(__name__)

# 模型映射 (ModelScope 国内源)
MODEL_MAP = {
    "tiny": "pengzhendong/faster-whisper-tiny",
    "base": "pengzhendong/faster-whisper-base",
    "small": "pengzhendong/faster-whisper-small",
    "medium": "pengzhendong/faster-whisper-medium",
    "large-v1": "pengzhendong/faster-whisper-large-v1",
    "large-v2": "pengzhendong/faster-whisper-large-v2",
    "large-v3": "pengzhendong/faster-whisper-large-v3",
    "large-v3-turbo": "pengzhendong/faster-whisper-large-v3-turbo",
}


class WhisperTranscriber:
    """Whisper 转录器"""

    def __init__(
        self,
        model_size: str = "base",
        device: str = "auto",
        compute_type: str = None,
        model_dir: str = None,
        language: str = None
    ):
        """
        初始化转录器

        :param model_size: 模型大小 (tiny, base, small, medium, large-v3)
        :param device: 设备 (auto, cpu, cuda)
        :param compute_type: 计算类型 (float16, int8)
        :param model_dir: 模型存储目录
        :param language: 强制语言 (None 自动检测)
        """
        self.model_size = model_size
        self.device = self._detect_device(device)
        self.compute_type = compute_type or ("float16" if self.device == "cuda" else "int8")
        self.model_dir = Path(model_dir or Path.home() / ".cache" / "whisper")
        self.language = language

        self.model = self._load_model()
        logger.info(f"Whisper 转录器初始化完成: model={model_size}, device={self.device}")

    def _detect_device(self, device: str) -> str:
        """检测可用设备"""
        if device != "auto":
            return device

        try:
            import torch
            if torch.cuda.is_available():
                logger.info("检测到 CUDA，使用 GPU")
                return "cuda"
        except ImportError:
            pass

        logger.info("使用 CPU")
        return "cpu"

    def _load_model(self):
        """加载模型"""
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise ImportError("需要安装 faster-whisper: pip install faster-whisper")

        model_path = self.model_dir / f"whisper-{self.model_size}"

        # 检查本地模型是否存在
        if not model_path.exists():
            logger.info(f"模型 {self.model_size} 不存在，开始下载...")
            model_path = self._download_model()
            logger.info("模型下载完成")

        return WhisperModel(
            model_size_or_path=str(model_path),
            device=self.device,
            compute_type=self.compute_type,
        )

    def _download_model(self) -> Path:
        """从 ModelScope 下载模型"""
        try:
            from modelscope import snapshot_download
        except ImportError:
            raise ImportError("需要安装 modelscope: pip install modelscope")

        repo_id = MODEL_MAP.get(self.model_size)
        if not repo_id:
            raise ValueError(f"不支持的模型大小: {self.model_size}")

        model_path = self.model_dir / f"whisper-{self.model_size}"
        model_path.parent.mkdir(parents=True, exist_ok=True)

        return snapshot_download(
            repo_id,
            local_dir=str(model_path),
        )

    def transcript(
        self,
        file_path: str,
        vad_filter: bool = True,
        vad_parameters: dict = None,
        word_timestamps: bool = True,
        beam_size: int = 5
    ) -> TranscriptResult:
        """
        转录音频/视频

        :param file_path: 音频/视频文件路径
        :param vad_filter: 是否启用 VAD (语音活动检测)
        :param vad_parameters: VAD 参数
        :param word_timestamps: 是否生成词级时间戳
        :param beam_size: Beam search 大小
        :return: TranscriptResult
        """
        if vad_parameters is None:
            vad_parameters = {
                'threshold': 0.5,              # 语音检测阈值 (0-1)
                'min_speech_duration_ms': 250, # 最小语音时长
                'min_silence_duration_ms': 500, # 最小静音时长
            }

        logger.info(f"开始转录: {file_path}")

        segments_raw, info = self.model.transcribe(
            file_path,
            vad_filter=vad_filter,
            vad_parameters=vad_parameters,
            word_timestamps=word_timestamps,
            beam_size=beam_size,
            language=self.language,
        )

        segments = []
        full_text = ""

        for seg in segments_raw:
            text = seg.text.strip()
            if text:
                full_text += text + " "
                segments.append(TranscriptSegment(
                    start=round(seg.start, 2),
                    end=round(seg.end, 2),
                    text=text
                ))

        logger.info(f"转录完成: {len(segments)} 段, 时长 {info.duration:.2f}s")

        return TranscriptResult(
            language=info.language,
            full_text=full_text.strip(),
            segments=segments,
            duration=info.duration,
            raw={'model': self.model_size, 'device': self.device}
        )


class GroqTranscriber:
    """Groq 云端转录器 (API)"""

    def __init__(self, api_key: str = None, model: str = "whisper-large-v3-turbo"):
        """
        初始化 Groq 转录器

        :param api_key: Groq API Key
        :param model: 模型名称
        """
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model = model

        if not self.api_key:
            raise ValueError("需要设置 GROQ_API_KEY 环境变量")

    def transcript(self, file_path: str) -> TranscriptResult:
        """使用 Groq API 转录"""
        try:
            from groq import Groq
        except ImportError:
            raise ImportError("需要安装 groq: pip install groq")

        client = Groq(api_key=self.api_key)

        with open(file_path, "rb") as f:
            transcription = client.audio.transcriptions.create(
                file=f,
                model=self.model,
                response_format="verbose_json",
            )

        # 解析结果
        segments = []
        if hasattr(transcription, 'segments'):
            for seg in transcription.segments:
                segments.append(TranscriptSegment(
                    start=seg.start,
                    end=seg.end,
                    text=seg.text.strip()
                ))

        return TranscriptResult(
            language=transcription.language if hasattr(transcription, 'language') else 'zh',
            full_text=transcription.text,
            segments=segments,
            raw={'model': self.model, 'provider': 'groq'}
        )


def get_transcriber(
    transcriber_type: str = "fast-whisper",
    **kwargs
):
    """
    获取转录器实例

    :param transcriber_type: 转录器类型 (fast-whisper, groq)
    :param kwargs: 转录器参数
    :return: 转录器实例
    """
    if transcriber_type == "fast-whisper":
        return WhisperTranscriber(**kwargs)
    elif transcriber_type == "groq":
        return GroqTranscriber(**kwargs)
    else:
        raise ValueError(f"不支持的转录器类型: {transcriber_type}")
