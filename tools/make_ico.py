# -*- coding: utf-8 -*-
"""将 assets 下的各尺寸 PNG 合成 Windows 多尺寸 icon.ico（用 Pillow）"""

from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).parent.parent / "assets"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def main():
    base = Image.open(ASSETS / "icon_512.png")
    base.save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(s, s) for s in SIZES],
    )
    print(f"ICO 已生成: {ASSETS / 'icon.ico'}")


if __name__ == "__main__":
    main()
