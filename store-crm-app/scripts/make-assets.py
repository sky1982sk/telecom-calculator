#!/usr/bin/env python3
"""앱 아이콘·스플래시 원본을 만든다 (Pillow). 앱 번들에는 `@capacitor/assets` 가 이 파일들로 생성한다.

    python3 scripts/make-assets.py

- assets/icon.png            1024×1024  (전체 아이콘)
- assets/icon-foreground.png 1024×1024  (적응형 아이콘 앞면, 안전 영역 안)
- assets/icon-background.png 1024×1024  (적응형 아이콘 배경)
- assets/splash.png / splash-dark.png  2732×2732
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

BRAND_FROM = (99, 102, 241)    # #6366f1
BRAND_TO = (67, 56, 202)       # #4338ca
WHITE = (255, 255, 255, 255)


def gradient(size: int, top: tuple, bottom: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        d.line([(0, y), (size, y)], fill=c)
    return img


def glyph(size: int, stroke: int) -> Image.Image:
    """가운데 정렬된 휴대폰 + 체크 표시 (흰색)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = int(size * 0.40)
    h = int(size * 0.62)
    x0 = (size - w) // 2
    y0 = (size - h) // 2
    r = int(size * 0.07)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=r, outline=WHITE, width=stroke)

    # 체크
    cx = x0 + w * 0.26
    cy = y0 + h * 0.52
    d.line([(cx, cy), (cx + w * 0.18, cy + h * 0.14), (cx + w * 0.48, cy - h * 0.12)],
           fill=WHITE, width=stroke, joint="curve")

    # 아래 스피커 홈
    d.rounded_rectangle(
        [x0 + w * 0.38, y0 + h * 0.86, x0 + w * 0.62, y0 + h * 0.86 + stroke],
        radius=stroke // 2, fill=WHITE)
    return img


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    S = 1024

    bg = gradient(S, BRAND_FROM, BRAND_TO)
    icon = bg.copy()
    icon.alpha_composite(glyph(S, stroke=int(S * 0.045)))
    icon.save(ASSETS / "icon.png")

    gradient(S, BRAND_FROM, BRAND_TO).save(ASSETS / "icon-background.png")

    fg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    inner = glyph(int(S * 0.66), stroke=int(S * 0.66 * 0.05))
    fg.alpha_composite(inner, ((S - inner.width) // 2, (S - inner.height) // 2))
    fg.save(ASSETS / "icon-foreground.png")

    for name, tone in (("splash.png", BRAND_FROM), ("splash-dark.png", (11, 16, 32))):
        sp = Image.new("RGBA", (2732, 2732), tone + (255,))
        mark = glyph(900, stroke=42)
        sp.alpha_composite(mark, ((2732 - 900) // 2, (2732 - 900) // 2))
        sp.save(ASSETS / name)

    for f in sorted(ASSETS.glob("*.png")):
        print(f"{f.name}: {Image.open(f).size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
