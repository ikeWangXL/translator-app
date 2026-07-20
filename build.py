# -*- coding: utf-8 -*-
"""
翻译助手 — 打包脚本

使用 PyInstaller 按 build.spec 打包为单个 exe 文件。
运行方式：
    pip install -r requirements.txt
    python build.py

生成的 exe 在 dist/ 目录下。
"""

import os
import sys
import shutil
from pathlib import Path

# 确保 PyInstaller 已安装
try:
    import PyInstaller
except ImportError:
    print("请先安装 PyInstaller: pip install pyinstaller")
    sys.exit(1)


def build():
    """执行打包（配置统一维护在 build.spec，路径均相对于本脚本所在目录）"""
    app_dir = Path(__file__).parent

    # 清理旧的打包文件
    for d in ["build", "dist"]:
        shutil.rmtree(app_dir / d, ignore_errors=True)

    args = [
        sys.executable, "-m", "PyInstaller",
        "--clean", "-y",
        str(app_dir / "build.spec"),
    ]

    print("开始打包...")
    os.chdir(app_dir)
    code = os.system(" ".join(f'"{a}"' if " " in a else a for a in args))
    if code != 0:
        print("打包失败！")
        sys.exit(code)
    print("打包完成！")

    # 检查输出
    dist_dir = app_dir / "dist"
    if dist_dir.exists():
        for f in dist_dir.iterdir():
            size_mb = f.stat().st_size / 1024 / 1024
            print(f"  输出: {f.name} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    build()
