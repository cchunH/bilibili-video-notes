import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bilibili_downloader as bd


class DownloaderNetworkTests(unittest.TestCase):
    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_default_mode_is_auto(self):
        with patch.dict(os.environ, {}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            self.assertEqual(downloader._proxy_mode(), "auto")

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_force_direct_compat(self):
        with patch.dict(os.environ, {"BILI_FORCE_DIRECT": "true"}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            self.assertEqual(downloader._proxy_mode(), "direct")

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_auto_mode_adds_proxy_candidate(self):
        with patch.dict(os.environ, {"BILI_PROXY_URL": "http://127.0.0.1:7890"}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            strategies = downloader._network_strategies()
            self.assertEqual(strategies[0].name, "direct")
            self.assertTrue(any(s.proxy_url == "http://127.0.0.1:7890" for s in strategies))

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_discover_clash_proxy_by_port_probe(self):
        with patch.dict(os.environ, {"CLASH_HTTP_PORT": "7890"}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            with patch.object(downloader, "_discover_wsl_hosts", return_value=["10.0.0.1"]):
                with patch.object(
                    downloader,
                    "_port_open",
                    side_effect=lambda host, port, timeout=0.6: host == "10.0.0.1" and port == 7890,
                ):
                    self.assertEqual(downloader._discover_clash_proxy(), "http://10.0.0.1:7890")

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_discover_windows_system_proxy(self):
        with patch.dict(os.environ, {}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            reg_output = (
                "ProxyEnable    REG_DWORD    0x1\n"
                "ProxyServer    REG_SZ       127.0.0.1:7890\n"
            )
            with patch.object(
                bd.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout=reg_output, stderr=""),
            ):
                with patch.object(downloader, "_discover_wsl_hosts", return_value=["10.0.0.1"]):
                    with patch.object(
                        downloader,
                        "_port_open",
                        side_effect=lambda host, port, timeout=0.6: host == "10.0.0.1" and port == 7890,
                    ):
                        self.assertEqual(
                            downloader._discover_windows_system_proxy(),
                            "http://10.0.0.1:7890",
                        )

    @patch.object(bd, "YT_DLP_AVAILABLE", True)
    def test_read_windows_proxy_settings(self):
        with patch.dict(os.environ, {}, clear=True):
            downloader = bd.BilibiliDownloader(bd.DownloadConfig())
            reg_output = (
                "ProxyEnable    REG_DWORD    0x1\n"
                "ProxyServer    REG_SZ       127.0.0.1:7897\n"
            )
            with patch.object(
                bd.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout=reg_output, stderr=""),
            ):
                enabled, proxy = downloader._read_windows_proxy_settings()
                self.assertTrue(enabled)
                self.assertEqual(proxy, "127.0.0.1:7897")


if __name__ == "__main__":
    unittest.main()
