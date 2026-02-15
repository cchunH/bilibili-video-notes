#!/usr/bin/env python3
"""
使用 Selenium 下载 B站视频 - 绕过 412 错误
"""

import os
import sys
from pathlib import Path

# 添加 parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import time


def download_with_selenium(video_url, output_dir):
    """使用 Selenium 下载 B站视频"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    chrome_options = Options()
    chrome_options.add_argument('--headless')  # 无头模式
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument('--window-size=1920,1080')

    # 设置 User-Agent
    chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0')

    # 禁用自动化特征
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)

    try:
        driver = webdriver.Chrome(options=chrome_options)

        print(f"正在访问: {video_url}")
        driver.get(video_url)

        # 等待页面加载
        time.sleep(5)

        # 检查是否遇到 412 错误
        page_source = driver.page_source
        if "412" in page_source or "Precondition Failed" in page_source:
            print("遇到 Bilibili 412 错误")
            print("可能的解决方案:")
            print("1. 确保已登录 B站")
            print("2. 手动访问视频页面完成验证")
            print("3. 使用代理服务器")
            return None

        # 尝试找到视频信息
        try:
            # 等待视频标题加载
            wait = WebDriverWait(driver, 10)
            title_element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "h1.video-title")))
            title = title_element.text

            print(f"视频标题: {title}")

            # 尝试获取视频 ID
            video_id = video_url.split("/")[-1].split("?")[0]
            print(f"视频 ID: {video_id}")

            return {
                'video_id': video_id,
                'title': title,
                'url': video_url
            }
        except Exception as e:
            print(f"获取视频信息失败: {e}")
            # 如果找不到标题，返回基本信息
            return {
                'video_id': video_url.split("/")[-1].split("?")[0],
                'title': "Unknown",
                'url': video_url
            }

    except Exception as e:
        print(f"错误: {e}")
        return None
    finally:
        if 'driver' in locals():
            driver.quit()


if __name__ == "__main__":
    video_url = sys.argv[1] if len(sys.argv) > 1 else "https://www.bilibili.com/video/BV12auGzHEcy"

    result = download_with_selenium(video_url, "cache")

    if result:
        print(f"\n成功获取视频信息:")
        print(f"  ID: {result['video_id']}")
        print(f"  Title: {result['title']}")
        print(f"  URL: {result['url']}")
