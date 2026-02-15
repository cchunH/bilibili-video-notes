#!/usr/bin/env python3
"""
B站视频下载器 - 优化版
使用更好的请求头和重试机制
"""

import os
import re
import json
import logging
import socket
import subprocess
from pathlib import Path
from contextlib import contextmanager
from typing import Optional, List, Union, Callable
from dataclasses import dataclass
from system_tools import resolve_ffmpeg

try:
    import yt_dlp
    YT_DLP_AVAILABLE = True
except ImportError:
    YT_DLP_AVAILABLE = False

import requests

from models import AudioMeta, TranscriptResult, TranscriptSegment

logger = logging.getLogger(__name__)


@dataclass
class DownloadConfig:
    """下载配置"""
    cookies_file: str = None
    output_dir: str = None
    audio_quality: str = "64"
    video_quality: str = "480p"
    prefer_subtitle: bool = True

    def __post_init__(self):
        # 确保 cookies_file 有默认值
        if self.cookies_file is None:
            self.cookies_file = ""


@dataclass(frozen=True)
class NetworkStrategy:
    """网络访问策略（直连/代理）。"""

    name: str
    proxy_url: Optional[str]
    disable_env_proxy: bool = False


class BilibiliDownloader:
    """B站视频下载器"""

    def __init__(self, config: DownloadConfig = None):
        self.config = config or DownloadConfig()

        if not YT_DLP_AVAILABLE:
            raise ImportError("需要安装 yt-dlp: pip install yt-dlp")

    def _build_ydl_opts(
        self,
        extra_opts: dict = None,
        playlist_index: int = None,
        strategy: Optional[NetworkStrategy] = None,
    ) -> dict:
        """构建 yt-dlp 配置"""
        opts = {
            'noplaylist': True,  # 不下载播放列表
            'quiet': False,
            'no_warnings': False,
            'extract_flat': False,
            'retries': 3,
            'fragment_retries': 3,
            'socket_timeout': 20,
            'http_headers': {
                'User-Agent': (
                    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                    'AppleWebKit/537.36 (KHTML, like Gecko) '
                    'Chrome/132.0.0.0 Safari/537.36'
                ),
                'Referer': 'https://www.bilibili.com',
                'Origin': 'https://www.bilibili.com',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            },
        }

        # Cookie 配置
        disable_cookies = self._is_truthy(os.getenv("BILI_DISABLE_COOKIES"))
        cookie_file = None if disable_cookies else self._resolve_cookie_file()
        if cookie_file:
            opts['cookiefile'] = str(cookie_file)
            logger.info("使用 cookies 文件: %s", cookie_file)
        else:
            opts['nocookies'] = True
            if disable_cookies:
                logger.info("已禁用 cookies (BILI_DISABLE_COOKIES=true)")
            else:
                logger.info("未发现可用 cookies 文件，禁用 cookies")

        strategy = strategy or NetworkStrategy(name="direct", proxy_url=None, disable_env_proxy=True)
        if strategy.proxy_url:
            opts['proxy'] = strategy.proxy_url
            logger.info("下载模式: 代理 (%s)", strategy.proxy_url)
        elif strategy.disable_env_proxy:
            opts['proxy'] = None
            opts['headers'] = {'Yt-Dlp-Proxy': 'none'}
            logger.info("下载模式: 直连（禁用环境代理）")
        else:
            logger.info("下载模式: 继承环境代理")

        # 如果指定了播放列表索引，强制下载特定条目
        if playlist_index is not None:
            opts['playlist_items'] = str(playlist_index)

        if extra_opts:
            opts.update(extra_opts)

        return opts

    def _use_direct_connection(self) -> bool:
        value = os.getenv("BILI_FORCE_DIRECT")
        if value is None:
            return False
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _is_truthy(value: Optional[str]) -> bool:
        if value is None:
            return False
        return value.strip().lower() in {"1", "true", "yes", "on"}

    def _proxy_mode(self) -> str:
        """
        代理策略：
        - direct: 只直连
        - proxy: 只代理
        - auto: 代理和直连都尝试
        兼容旧键 BILI_FORCE_DIRECT。
        """
        mode = (os.getenv("BILI_PROXY_MODE", "") or "").strip().lower()
        if mode in {"direct", "proxy", "auto"}:
            return mode
        if "BILI_FORCE_DIRECT" in os.environ:
            return "direct" if self._use_direct_connection() else "auto"
        return "auto"

    @staticmethod
    def _port_open(host: str, port: int, timeout: float = 0.6) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def _split_ports(raw: Optional[str], default: List[int]) -> List[int]:
        if not raw:
            return default
        ports: List[int] = []
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                ports.append(int(part))
            except ValueError:
                continue
        return ports or default

    def _discover_wsl_hosts(self) -> List[str]:
        hosts: List[str] = []
        resolv_path = Path("/etc/resolv.conf")
        if resolv_path.exists():
            try:
                for line in resolv_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith("nameserver"):
                        parts = line.split()
                        if len(parts) >= 2:
                            hosts.append(parts[1].strip())
            except Exception:
                pass

        try:
            result = subprocess.run(
                ["ip", "route"],
                capture_output=True,
                text=True,
                check=False,
            )
            for line in result.stdout.splitlines():
                if line.startswith("default via "):
                    parts = line.split()
                    if len(parts) >= 3:
                        hosts.append(parts[2].strip())
                        break
        except Exception:
            pass

        dedup: List[str] = []
        seen = set()
        for host in hosts:
            if host and host not in seen:
                seen.add(host)
                dedup.append(host)
        return dedup

    def _collect_env_proxy_candidates(self) -> List[str]:
        raw = [
            os.getenv("BILI_PROXY_URL"),
            os.getenv("HTTPS_PROXY"),
            os.getenv("HTTP_PROXY"),
            os.getenv("ALL_PROXY"),
            os.getenv("https_proxy"),
            os.getenv("http_proxy"),
            os.getenv("all_proxy"),
        ]
        proxies: List[str] = []
        seen = set()
        for item in raw:
            if not item:
                continue
            proxy = item.strip()
            if not proxy or proxy in seen:
                continue
            seen.add(proxy)
            proxies.append(proxy)
        return proxies

    def _parse_proxy_host_port(self, value: str) -> Optional[tuple]:
        if not value:
            return None
        text = value.strip()
        if "://" in text:
            text = text.split("://", 1)[1]
        if "@" in text:
            text = text.rsplit("@", 1)[1]
        if ":" not in text:
            return None
        host, port_text = text.rsplit(":", 1)
        host = host.strip(" []")
        try:
            port = int(port_text.strip())
        except ValueError:
            return None
        if not host:
            return None
        return host, port

    def _read_windows_proxy_settings(self) -> tuple:
        """读取 Windows 系统代理配置: (enabled, proxy_server_raw)。"""
        if os.name != "posix":
            return False, None
        try:
            result = subprocess.run(
                [
                    "cmd.exe",
                    "/C",
                    "reg query \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings\"",
                ],
                capture_output=True,
                text=False,
                check=False,
            )
        except Exception:
            return False, None

        if result.returncode != 0:
            return False, None

        stdout = result.stdout.decode("utf-8", errors="ignore") if isinstance(result.stdout, (bytes, bytearray)) else (result.stdout or "")
        stderr = result.stderr.decode("utf-8", errors="ignore") if isinstance(result.stderr, (bytes, bytearray)) else (result.stderr or "")
        output = stdout + "\n" + stderr
        enabled = False
        proxy_server = None
        for line in output.splitlines():
            text = line.strip()
            if not text:
                continue
            if text.startswith("ProxyEnable") and "0x1" in text.lower():
                enabled = True
            if text.startswith("ProxyServer"):
                parts = text.split()
                if parts:
                    proxy_server = parts[-1]
        return enabled, proxy_server

    def _discover_windows_system_proxy(self) -> Optional[str]:
        """
        在 WSL 下读取 Windows 系统代理（如 Clash 开启系统代理时）。
        返回 http://host:port 或 socks5://host:port。
        """
        enabled, proxy_server = self._read_windows_proxy_settings()
        if not enabled or not proxy_server:
            return None

        entries = {}
        for chunk in proxy_server.split(";"):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "=" in chunk:
                key, value = chunk.split("=", 1)
                entries[key.strip().lower()] = value.strip()
            else:
                entries["http"] = chunk

        scheme = "http"
        selected = entries.get("https") or entries.get("http")
        if not selected and entries.get("socks"):
            selected = entries["socks"]
            scheme = "socks5"
        if not selected:
            return None

        parsed = self._parse_proxy_host_port(selected)
        if not parsed:
            return None
        host, port = parsed

        host_candidates = [host]
        if host in {"127.0.0.1", "localhost"}:
            host_candidates.extend(self._discover_wsl_hosts())

        seen = set()
        for item in host_candidates:
            if not item or item in seen:
                continue
            seen.add(item)
            if self._port_open(item, port):
                return f"{scheme}://{item}:{port}"
        return None

    def _resolve_cookie_file(self) -> Optional[Path]:
        candidates: List[Path] = []
        if self.config.cookies_file:
            candidates.append(Path(self.config.cookies_file))
        candidates.extend([Path("bilibili_cookies.txt"), Path("cookies.txt")])

        seen = set()
        for path in candidates:
            if not path:
                continue
            resolved = path.expanduser()
            key = str(resolved)
            if key in seen:
                continue
            seen.add(key)
            if resolved.exists() and resolved.is_file():
                return resolved
        return None

    def _discover_clash_proxy(self) -> Optional[str]:
        explicit = os.getenv("CLASH_HTTP_PROXY")
        if explicit:
            return explicit.strip()

        hosts = ["127.0.0.1", "localhost"]
        wsl_host = os.getenv("WSL_HOST_IP")
        if wsl_host:
            hosts.append(wsl_host.strip())
        hosts.extend(self._discover_wsl_hosts())

        ports = self._split_ports(os.getenv("CLASH_HTTP_PORT"), [7890, 7897, 7891])
        for host in hosts:
            for port in ports:
                if self._port_open(host, port):
                    return f"http://{host}:{port}"
        return None

    def _network_strategies(self) -> List[NetworkStrategy]:
        mode = self._proxy_mode()
        env_proxies = self._collect_env_proxy_candidates()
        win_proxy = self._discover_windows_system_proxy()
        if win_proxy and win_proxy not in env_proxies:
            env_proxies.append(win_proxy)
        clash_proxy = self._discover_clash_proxy()
        if clash_proxy and clash_proxy not in env_proxies:
            env_proxies.append(clash_proxy)

        proxies: List[NetworkStrategy] = [
            NetworkStrategy(name=f"proxy[{idx + 1}]", proxy_url=proxy)
            for idx, proxy in enumerate(env_proxies)
        ]
        direct = NetworkStrategy(name="direct", proxy_url=None, disable_env_proxy=True)

        if mode == "direct":
            return [direct]
        if mode == "proxy":
            if not proxies:
                logger.warning("BILI_PROXY_MODE=proxy 但未发现可用代理，回退到直连")
                return [direct]
            return proxies

        prefer_proxy = self._is_truthy(os.getenv("BILI_PREFER_PROXY"))
        if prefer_proxy and proxies:
            return proxies + [direct]
        return [direct] + proxies

    @contextmanager
    def _apply_network_strategy(self, strategy: NetworkStrategy):
        proxy_keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
        old = {key: os.environ.get(key) for key in proxy_keys}
        try:
            if strategy.disable_env_proxy:
                for key in proxy_keys:
                    os.environ.pop(key, None)
            elif strategy.proxy_url:
                for key in proxy_keys:
                    os.environ[key] = strategy.proxy_url
            yield
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    @staticmethod
    def _is_retryable_network_error(exc: Exception) -> bool:
        message = str(exc).lower()
        keywords = (
            "http error 412",
            "http error 429",
            "timed out",
            "timeout",
            "connection reset",
            "network is unreachable",
            "name or service not known",
            "unable to download webpage",
            "proxyerror",
            "temporarily unavailable",
            "ssl",
        )
        return any(word in message for word in keywords)

    @staticmethod
    def _is_http_412(exc: Exception) -> bool:
        return "http error 412" in str(exc).lower()

    def _bilibili_412_guidance(self) -> str:
        enabled, proxy_server = self._read_windows_proxy_settings()
        if enabled and proxy_server:
            return (
                "检测到 B站 412，且 Windows 系统代理处于开启状态。"
                f"当前 ProxyServer={proxy_server}。请在 Clash 规则中将 "
                "bilibili.com / b23.tv / hdslb.com 设为 DIRECT，"
                "或临时关闭 TUN/系统代理后重试。"
            )
        return (
            "检测到 B站 412。通常与代理出口或 cookies 状态有关，"
            "请优先尝试关闭代理后重试，或刷新 cookies 文件。"
        )

    def _run_with_network_retry(
        self,
        operation: str,
        runner: Callable[[NetworkStrategy], Union[AudioMeta, str, Optional[TranscriptResult], dict]],
    ) -> Union[AudioMeta, str, Optional[TranscriptResult], dict]:
        strategies = self._network_strategies()
        if not strategies:
            raise RuntimeError("未找到可用网络策略")

        last_exc: Optional[Exception] = None
        for idx, strategy in enumerate(strategies):
            logger.info("网络策略[%s/%s]: %s", idx + 1, len(strategies), strategy.name)
            try:
                with self._apply_network_strategy(strategy):
                    return runner(strategy)
            except Exception as exc:
                last_exc = exc
                can_retry = idx < len(strategies) - 1 and self._is_retryable_network_error(exc)
                if can_retry:
                    logger.warning("%s 失败(%s): %s; 尝试下一策略", operation, strategy.name, exc)
                    continue
                if self._is_http_412(exc):
                    raise RuntimeError(f"{exc}\n{self._bilibili_412_guidance()}") from exc
                raise

        if last_exc:
            raise last_exc
        raise RuntimeError(f"{operation}失败")

    def extract_video_id(self, url: str) -> Optional[str]:
        """从 URL 提取视频 ID (BV号)"""
        if "b23.tv" in url:
            url = self._resolve_short_url(url)

        match = re.search(r"BV([0-9A-Za-z]+)", url)
        return f"BV{match.group(1)}" if match else None

    def _resolve_short_url(self, short_url: str) -> str:
        """解析短链接"""
        try:
            response = requests.head(short_url, allow_redirects=True, timeout=10)
            return response.url
        except requests.RequestException:
            return short_url

    def _extract_playlist_index(self, video_url: str) -> Optional[int]:
        match = re.search(r'[?&]p=(\d+)', video_url)
        return int(match.group(1)) if match else None

    def _candidate_video_stems(
        self,
        *,
        video_id: str,
        playlist_index: Optional[int],
        info_id: Optional[str] = None,
    ) -> List[str]:
        stems = [video_id]
        if playlist_index is not None:
            stems.append(f"{video_id}_p{playlist_index}")
        if info_id:
            stems.append(info_id)
        # 去重并保序
        seen = set()
        ordered: List[str] = []
        for stem in stems:
            if stem and stem not in seen:
                seen.add(stem)
                ordered.append(stem)
        return ordered

    def _find_existing_video_file(self, output_dir: Path, stems: List[str]) -> Optional[Path]:
        extensions = ("mp4", "mkv", "webm")
        candidates: List[Path] = []

        for stem in stems:
            for ext in extensions:
                candidates.extend(sorted(output_dir.glob(f"{stem}*.{ext}")))

        if not candidates:
            return None

        candidates = [p for p in candidates if p.exists() and p.stat().st_size > 0]
        if not candidates:
            return None
        # 优先最近生成的文件
        return max(candidates, key=lambda p: p.stat().st_mtime)

    def _detect_downloaded_video_path(
        self,
        *,
        info: dict,
        output_dir: Path,
        video_id: str,
        playlist_index: Optional[int],
    ) -> Optional[Path]:
        # 先尝试 yt-dlp 返回的明确路径
        direct_candidates: List[Path] = []
        for key in ("_filename", "filepath"):
            value = info.get(key)
            if value:
                direct_candidates.append(Path(value))

        for item in info.get("requested_downloads", []) or []:
            path = item.get("filepath")
            if path:
                direct_candidates.append(Path(path))

        for path in direct_candidates:
            if path.exists() and path.suffix.lower() in {".mp4", ".mkv", ".webm"}:
                return path

        stems = self._candidate_video_stems(
            video_id=video_id,
            playlist_index=playlist_index,
            info_id=info.get("id"),
        )
        return self._find_existing_video_file(output_dir, stems)

    def download_audio(
        self,
        video_url: str,
        output_dir: str = None
    ) -> AudioMeta:
        """使用 yt-dlp 下载音频到 MP3"""
        output_dir = Path(output_dir or self.config.output_dir or Path.cwd() / "downloads")
        output_dir.mkdir(parents=True, exist_ok=True)

        video_id = self.extract_video_id(video_url)
        if not video_id:
            raise ValueError(f"无法提取视频 ID: {video_url}")
        playlist_index = self._extract_playlist_index(video_url)

        def _attempt(strategy: NetworkStrategy) -> AudioMeta:
            ydl_opts = self._build_ydl_opts(
                {
                    'format': 'bestaudio[ext=m4a]/bestaudio/best',
                    'outtmpl': str(output_dir / '%(id)s.%(ext)s'),
                    'keep_video': True,  # 保留合并后的视频文件供后续抽帧使用
                },
                playlist_index=playlist_index,
                strategy=strategy,
            )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)

                m4a_path = None
                for ext in ['m4a', 'mp3']:
                    file_path = output_dir / f"{video_id}.{ext}"
                    if file_path.exists():
                        m4a_path = file_path
                        break

                if not m4a_path:
                    for f in output_dir.glob(f"{video_id}_[0-9]*.m4a"):
                        if f.exists():
                            m4a_path = f
                            break
                    if not m4a_path:
                        for f in output_dir.glob(f"{video_id}*.m4a"):
                            m4a_path = f
                            break

                if not m4a_path:
                    existing = list(output_dir.glob(f"{video_id}.*"))
                    logger.warning("未找到音频文件 %s.*，目录文件: %s", video_id, existing)
                    raise FileNotFoundError(f"音频文件未找到，输出目录: {output_dir}")

                mp3_path = m4a_path.with_suffix('.mp3')
                if not mp3_path.exists():
                    self._convert_to_mp3(str(m4a_path), str(mp3_path))
                    m4a_path.unlink()

                existing_video = self._find_existing_video_file(
                    output_dir,
                    self._candidate_video_stems(
                        video_id=video_id,
                        playlist_index=playlist_index,
                        info_id=info.get('id'),
                    ),
                )

                return AudioMeta(
                    video_id=video_id,
                    title=info.get('title', 'Unknown'),
                    duration=info.get('duration', 0),
                    platform='bilibili',
                    file_path=str(mp3_path),
                    cover_url=info.get('thumbnail'),
                    video_path=str(existing_video) if existing_video else None,
                    raw_info=info,
                )

        try:
            result = self._run_with_network_retry("音频下载", _attempt)
            logger.info("下载完成: %s", result.file_path)
            return result
        except Exception as e:
            logger.error("下载失败: %s", e)
            raise

    def _convert_to_mp3(self, input_path: str, output_path: str):
        """使用 ffmpeg 转换为 MP3"""
        ffmpeg_cmd = resolve_ffmpeg()
        if not ffmpeg_cmd:
            raise FileNotFoundError("找不到 ffmpeg，请确保已安装并添加到 PATH 或设置 FFMPEG_BIN")

        cmd = [
            ffmpeg_cmd,
            '-i', input_path,
            '-vn',
            '-ar', '16000',
            '-ac', '1',
            '-ab', '128k',
            '-y',
            output_path
        ]

        logger.info(f"正在转换为 MP3: {ffmpeg_cmd}")
        result = subprocess.run(cmd, capture_output=True)

        if result.returncode != 0:
            stderr = ""
            if result.stderr:
                try:
                    stderr = result.stderr.decode("utf-8", errors="ignore")
                except Exception:
                    stderr = str(result.stderr)
            raise Exception(f"FFmpeg 转换失败: {stderr}")

    def download_video(
        self,
        video_url: str,
        output_dir: str = None
    ) -> str:
        """下载完整视频（支持 B站视频流分离）"""
        output_dir = Path(output_dir or self.config.output_dir or Path.cwd() / "downloads")
        output_dir.mkdir(parents=True, exist_ok=True)

        video_id = self.extract_video_id(video_url)
        if not video_id:
            raise ValueError(f"无法提取视频 ID: {video_url}")
        playlist_index = self._extract_playlist_index(video_url)

        preexisting = self._find_existing_video_file(
            output_dir, self._candidate_video_stems(video_id=video_id, playlist_index=playlist_index)
        )
        if preexisting:
            logger.info(f"复用已存在视频: {preexisting}")
            return str(preexisting)

        def _attempt(strategy: NetworkStrategy) -> str:
            ydl_opts = self._build_ydl_opts(
                {
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
                    'outtmpl': str(output_dir / '%(id)s.%(ext)s'),
                    'merge_output_format': 'mp4',
                },
                playlist_index=playlist_index,
                strategy=strategy,
            )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)
                detected = self._detect_downloaded_video_path(
                    info=info,
                    output_dir=output_dir,
                    video_id=video_id,
                    playlist_index=playlist_index,
                )
                if detected:
                    logger.info("视频下载完成: %s", detected)
                    return str(detected)

            related = list(output_dir.glob(f"{video_id}*"))
            raise FileNotFoundError(f"下载完成但未定位到视频文件，候选文件: {related}")

        try:
            return self._run_with_network_retry("视频下载", _attempt)
        except Exception as e:
            logger.error("视频下载失败: %s", e)
            raise

    def download_subtitles(
        self,
        video_url: str,
        langs: List[str] = None
    ) -> Optional[TranscriptResult]:
        """获取 B站视频字幕"""
        if langs is None:
            langs = ['zh-Hans', 'zh', 'zh-CN', 'en']

        output_dir = Path(self.config.output_dir or Path.cwd() / "downloads")
        output_dir.mkdir(parents=True, exist_ok=True)
        video_id = self.extract_video_id(video_url)
        if not video_id:
            logger.warning("字幕获取失败：无法解析视频 ID: %s", video_url)
            return None
        playlist_index = self._extract_playlist_index(video_url)

        def _attempt(strategy: NetworkStrategy) -> Optional[TranscriptResult]:
            ydl_opts = self._build_ydl_opts(
                {
                    'writesubtitles': True,
                    'writeautomaticsub': True,
                    'subtitleslangs': langs,
                    'subtitlesformat': 'srt/json3/best',
                    'skip_download': True,
                    'outtmpl': str(output_dir / f'{video_id}.%(ext)s'),
                    'quiet': True,
                },
                playlist_index=playlist_index,
                strategy=strategy,
            )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)

            subtitles = info.get('requested_subtitles') or {}
            if not subtitles:
                return None

            detected_lang = None
            sub_info = None
            for lang in langs:
                if lang in subtitles:
                    detected_lang = lang
                    sub_info = subtitles[lang]
                    break

            if not sub_info:
                return None
            if 'data' in sub_info and sub_info['data']:
                return self._parse_json3_subtitle(sub_info['data'], detected_lang)

            ext = sub_info.get('ext', 'srt')
            subtitle_file = output_dir / f"{video_id}.{detected_lang}.{ext}"
            if subtitle_file.exists():
                if ext == 'json3':
                    return self._parse_json3_file(str(subtitle_file), detected_lang)
                return self._parse_srt_file(str(subtitle_file), detected_lang)
            return None

        try:
            return self._run_with_network_retry("字幕获取", _attempt)
        except Exception as e:
            logger.warning("获取字幕失败: %s", e)
            return None

    def _parse_json3_subtitle(self, data: dict, language: str) -> TranscriptResult:
        """解析 JSON3 格式字幕"""
        segments = []
        events = data.get('events', [])

        for event in events:
            start_ms = event.get('tStartMs', 0)
            duration_ms = event.get('dDurationMs', 0)
            segs = event.get('segs', [])
            text = ''.join(seg.get('utf8', '') for seg in segs).strip()

            if text:
                segments.append(TranscriptSegment(
                    start=start_ms / 1000.0,
                    end=(start_ms + duration_ms) / 1000.0,
                    text=text
                ))

        if not segments:
            return None

        return TranscriptResult(
            language=language,
            full_text=' '.join(s.text for s in segments),
            segments=segments,
            raw={'source': 'bilibili_subtitle', 'format': 'json3'}
        )

    def _parse_json3_file(self, file_path: str, language: str) -> TranscriptResult:
        """解析 JSON3 字幕文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return self._parse_json3_subtitle(data, language)

    def _parse_srt_file(self, file_path: str, language: str) -> TranscriptResult:
        """解析 SRT 字幕文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        segments = []
        pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\n|\n\d+\n|$)'

        for match in re.finditer(pattern, content, re.DOTALL):
            idx, start_time, end_time, text = match.groups()
            text = text.strip()

            if text:
                def time_to_seconds(t):
                    parts = t.replace(',', '.').split(':')
                    return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])

                segments.append(TranscriptSegment(
                    start=time_to_seconds(start_time),
                    end=time_to_seconds(end_time),
                    text=text
                ))

        if not segments:
            return None

        return TranscriptResult(
            language=language,
            full_text=' '.join(s.text for s in segments),
            segments=segments,
            raw={'source': 'bilibili_subtitle', 'format': 'srt'}
        )

    def get_video_info(self, video_url: str) -> dict:
        """获取视频信息（不下载）"""
        playlist_index = self._extract_playlist_index(video_url)

        def _attempt(strategy: NetworkStrategy) -> dict:
            ydl_opts = self._build_ydl_opts(
                {
                    'quiet': True,
                    'no_warnings': True,
                    'extract_flat': False,
                },
                playlist_index=playlist_index,
                strategy=strategy,
            )
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
            return {
                'video_id': info.get('id'),
                'title': info.get('title'),
                'duration': info.get('duration'),
                'description': info.get('description'),
                'uploader': info.get('uploader'),
                'view_count': info.get('view_count'),
                'thumbnail': info.get('thumbnail'),
                'tags': info.get('tags', []),
            }

        return self._run_with_network_retry("视频信息获取", _attempt)
