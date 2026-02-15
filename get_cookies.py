#!/usr/bin/env python3
"""
获取 B站 Cookie 脚本
从浏览器导出 cookies.txt
"""

import os
import json
from pathlib import Path


def get_cookies_txt():
    """创建 cookies.txt 文件"""

    print("=" * 60)
    print("B站 Cookie 获取指南")
    print("=" * 60)
    print()
    print("请按照以下步骤操作：")
    print()
    print("方法 1: 使用浏览器插件（推荐）")
    print("  1. 安装 'EditThisCookie' 或 'Get cookies.txt LOCALLY' 插件")
    print("  2. 访问 https://www.bilibili.com")
    print("  3. 点击插件图标，导出为 Netscape 格式")
    print("  4. 保存为 cookies.txt 到: bilibili-video-notes/cookies.txt")
    print()
    print("方法 2: 手动从开发者工具获取")
    print("  1. 访问 https://www.bilibili.com")
    print("  2. 按 F12 打开开发者工具")
    print("  3. 切换到 Application/应用 标签")
    print("  4. 左侧点击 Cookies -> https://www.bilibili.com")
    print("  5. 复制所有 cookie 到 cookies.txt（每行一个）")
    print("  6. 格式: domain\tTRUE\tpath\tTRUE\tage\tname\tvalue")
    print()
    print("方法 3: 使用 Python 脚本（需登录状态）")
    print("  python get_cookies_from_browser.py")
    print()
    print("=" * 60)

    # 创建目录
    script_dir = Path(__file__).parent
    cookies_path = script_dir / "cookies.txt"

    print(f"\ncookies.txt 将保存到: {cookies_path}")
    print(f"当前目录: {script_dir}")

    # 询问是否已创建
    if cookies_path.exists():
        print(f"\n检测到已存在 cookies.txt")
        print(f"大小: {cookies_path.stat().st_size} 字节")
        print(f"\n如需重新获取，请先删除旧文件")


def get_cookies_from_browser():
    """从浏览器获取 cookies（需要登录状态）"""
    try:
        import browser_cookie3
    except ImportError:
        print("需要安装: pip install browser-cookie3")
        return

    print("正在获取 cookies...")
    print("请确保已登录 B站")
    print()

    try:
        # 获取 Chrome cookies
        cookies = browser_cookie3.chrome(domain_name='.bilibili.com')

        with open('cookies.txt', 'w', encoding='utf-8') as f:
            for cookie in cookies:
                f.write(f"{cookie.domain}\tTRUE\t/\tTRUE\t{int(cookie.expires) if cookie.expires else 946684800}\t{cookie.name}\t{cookie.value}\n")

        print(f"✅ cookies.txt 已创建！")
    except Exception as e:
        print(f"❌ 获取失败: {e}")
        print("请检查是否已登录 B站，或使用浏览器插件方式")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--browser":
        get_cookies_from_browser()
    else:
        get_cookies_txt()
