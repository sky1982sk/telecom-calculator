#!/usr/bin/env python3
"""유료 부가서비스 경보 앱 아이콘·스플래시·스토어 이미지.

`assets/` 결과물을 `npx @capacitor/assets generate --android` 가 읽어
안드로이드 런처 아이콘(적응형 포함)과 스플래시로 바꾼다.

    python3 scripts/make-assets.py

만들어지는 파일
  assets/icon.png            1024×1024  대표 아이콘(빨강 + 흰 방패 + 느낌표)
  assets/icon-only.png       1024×1024  레거시 아이콘 원본
  assets/icon-foreground.png 1024×1024  적응형 앞면(투명)
  assets/icon-background.png 1024×1024  적응형 배경(빨강 그라데이션)
  assets/splash.png          2732×2732  라이트 스플래시
  assets/splash-dark.png     2732×2732  다크 스플래시
  store/play-icon-512.png     512×512   Play Console 앱 아이콘
  store/feature-graphic.png  1024×500   Play Console 프로모션 그래픽
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
STORE = ROOT / "store"
S = 4  # 슈퍼샘플링 배율

RED_TOP = (239, 68, 68)       # #ef4444
RED_BOTTOM = (153, 27, 27)    # #991b1b
RED_INK = (185, 28, 28)       # #b91c1c
BG_LIGHT = (244, 246, 251)    # #f4f6fb
BG_DARK = (11, 16, 32)        # #0b1020
FONT_KR = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"
FONT_KR_BOLD = FONT_KR


def gradient(size: int, c1, c2) -> Image.Image:
    small = 192
    base = Image.new("RGB", (small, small))
    px = base.load()
    for y in range(small):
        for x in range(small):
            t = (x / small) * 0.45 + (y / small) * 0.55
            px[x, y] = tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return base.resize((size, size), Image.BICUBIC).convert("RGBA")


def draw_shield(canvas: Image.Image, center, size: float,
                shield=(255, 255, 255, 255), mark=RED_INK + (255,)):
    """방패 + 느낌표. `size` 는 방패의 높이(px)."""
    d = ImageDraw.Draw(canvas)
    cx, cy = center
    h = size
    w = size * 0.86
    top = cy - h / 2

    shield_pts = [
        (cx - w / 2, top + h * 0.13),
        (cx - w / 2, top + h * 0.54),
        (cx, cy + h * 0.50),
        (cx + w / 2, top + h * 0.54),
        (cx + w / 2, top + h * 0.13),
        (cx, top),
    ]
    d.polygon(shield_pts, fill=shield)

    # 느낌표: 세로 막대 + 점
    bar_w = w * 0.115
    d.rounded_rectangle(
        [cx - bar_w / 2, cy - h * 0.20, cx + bar_w / 2, cy + h * 0.09],
        radius=bar_w * 0.45, fill=mark,
    )
    r = w * 0.075
    d.ellipse([cx - r, cy + h * 0.16, cx + r, cy + h * 0.16 + 2 * r], fill=mark)
    return canvas


def icon_full(size: int = 1024) -> Image.Image:
    canvas = gradient(size * S, RED_TOP, RED_BOTTOM)
    draw_shield(canvas, (size * S / 2, size * S / 2), size * S * 0.54)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_foreground(size: int = 1024) -> Image.Image:
    canvas = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    draw_shield(canvas, (size * S / 2, size * S / 2), size * S * 0.46)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_background(size: int = 1024) -> Image.Image:
    return gradient(size * S, RED_TOP, RED_BOTTOM).resize((size, size), Image.LANCZOS)


def splash(size: int = 2732, dark: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (BG_DARK if dark else BG_LIGHT) + (255,))
    if dark:
        draw_shield(canvas, (size / 2, size / 2), size * 0.105,
                    shield=(255, 255, 255, 255), mark=RED_TOP + (255,))
    else:
        draw_shield(canvas, (size / 2, size / 2), size * 0.105,
                    shield=RED_INK + (255,), mark=(255, 255, 255, 255))
    return canvas


def feature_graphic() -> Image.Image:
    w, h = 1024, 500
    canvas = gradient(max(w, h), RED_TOP, RED_BOTTOM).resize((w, h), Image.LANCZOS)
    glyph_canvas = Image.new("RGBA", (h, h), (0, 0, 0, 0))
    draw_shield(glyph_canvas, (h / 2, h / 2), h * 0.50)
    canvas.alpha_composite(glyph_canvas, (w - h + 30, 0))

    d = ImageDraw.Draw(canvas)
    max_w = 560

    def fit(text, start, min_size=18):
        size = start
        while size > min_size:
            f = ImageFont.truetype(FONT_KR_BOLD, size)
            if f.getlength(text) <= max_w:
                return f
            size -= 2
        return ImageFont.truetype(FONT_KR_BOLD, min_size)

    try:
        title = fit("유료 부가서비스 경보", 68)
        l1 = fit("모르고 가입되는 유료 서비스를", 33)
        l2 = fit("큰 글씨·큰 소리로 바로 알려 드려요", 30)
    except Exception:
        title = l1 = l2 = ImageFont.load_default()

    d.text((58, 138), "유료 부가서비스 경보", font=title, fill=(255, 255, 255, 255))
    d.text((60, 250), "모르고 가입되는 유료 서비스를", font=l1, fill=(255, 228, 230, 255))
    d.text((60, 300), "큰 글씨·큰 소리로 바로 알려 드려요", font=l2, fill=(255, 205, 210, 255))
    return canvas


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    STORE.mkdir(exist_ok=True)
    outputs = {}

    def save(img: Image.Image, path: Path) -> None:
        img.save(path)
        outputs[path.name] = path.stat().st_size

    save(icon_full(), ASSETS / "icon.png")
    save(icon_full(), ASSETS / "icon-only.png")
    save(icon_foreground(), ASSETS / "icon-foreground.png")
    save(icon_background(), ASSETS / "icon-background.png")
    save(splash(dark=False), ASSETS / "splash.png")
    save(splash(dark=True), ASSETS / "splash-dark.png")
    save(icon_full(512), STORE / "play-icon-512.png")
    save(feature_graphic(), STORE / "feature-graphic.png")

    for name, size in outputs.items():
        print(f"  {name:24s} {size/1024:8.1f} KB")


if __name__ == "__main__":
    main()
