#!/usr/bin/env python3
"""
Установщик и запуск FrameTrend Scraper Microservice
====================================================

Использование:
  python start.py          # установить и запустить
  python start.py --dev    # с reload (для разработки)
  python start.py --port 8002
"""

import subprocess
import sys
import os
import argparse

def run(cmd, **kwargs):
    print(f"\n▶ {cmd}")
    return subprocess.run(cmd, shell=True, **kwargs)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--port", default="8001")
    parser.add_argument("--skip-install", action="store_true")
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    if not args.skip_install:
        print("\n📦 Устанавливаем зависимости...")
        run(f"{sys.executable} -m pip install -r requirements.txt")

        print("\n🎭 Устанавливаем Playwright браузеры (для PyTok)...")
        run(f"{sys.executable} -m playwright install chromium")

    reload_flag = "--reload" if args.dev else ""
    print(f"\n🚀 Запускаем сервис на порту {args.port}...")
    print(f"   Документация: http://localhost:{args.port}/docs")
    print(f"   Тест: http://localhost:{args.port}/trends/tiktok?q=казахстан")
    print()

    run(
        f"{sys.executable} -m uvicorn main:app {reload_flag} "
        f"--host 0.0.0.0 --port {args.port}"
    )

if __name__ == "__main__":
    main()
