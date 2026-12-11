#!/usr/bin/env python3
"""어르신 연락처 안전금고 앱 아이콘·스플래시·스토어 이미지를 만든다.

`assets/` 결과물은 `npx @capacitor/assets generate --android` 가 그대로 읽어
안드로이드 런처 아이콘(적응형 포함)과 스플래시로 바꾼다.

    python3 scripts/make-assets.py

만들어지는 파일
  assets/icon.png            1024×1024  대표 아이콘
  assets/icon-only.png       1024×1024  레거시 아이콘 원본
  assets/icon-foreground.png 1024×1024  적응형 아이콘 앞면(투명)
  assets/icon-background.png 1024×1024  적응형 아이콘 배경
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

GREEN_TOP = (34, 139, 87)     # #228b57
GREEN_BOTTOM = (16, 69, 43)   # #10452b
BG_LIGHT = (246, 243, 236)    # #f6f3ec
BG_DARK = (20, 23, 21)        # #141715
FONT_KR = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"


def gradient(size: int, c1, c2) -> Image.Image:
    small = 192
    base = Image.new("RGB", (small, small))
    px = base.load()
    for y in range(small):
        for x in range(small):
            t = (x / small) * 0.55 + (y / small) * 0.45
            px[x, y] = tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return base.resize((size, size), Image.BICUBIC).convert("RGBA")


def draw_glyph(canvas: Image.Image, center, size: float, shield=(255, 255, 255, 255),
               person=GREEN_BOTTOM + (255,)):
    """금고 방패 + 자물쇠. `size` 는 방패의 높이(px)."""
    d = ImageDraw.Draw(canvas)
    cx, cy = center
    h = size
    w = size * 0.84
    top = cy - h / 2

    shield_pts = [
        (cx - w / 2, top + h * 0.10),
        (cx - w / 2, top + h * 0.52),
        (cx, cy + h * 0.50),
        (cx + w / 2, top + h * 0.52),
        (cx + w / 2, top + h * 0.10),
        (cx, top),
    ]
    d.polygon(shield_pts, fill=shield)

    # 자물쇠: 고리(반원 호) + 몸통
    lock_w = w * 0.40
    body_h = h * 0.26
    body_top = cy + h * 0.02
    stroke = max(1, round(h * 0.055))
    d.arc(
        [cx - lock_w * 0.30, body_top - h * 0.24, cx + lock_w * 0.30, body_top + h * 0.02],
        start=180, end=360, fill=person, width=stroke,
    )
    d.rounded_rectangle(
        [cx - lock_w / 2, body_top, cx + lock_w / 2, body_top + body_h],
        radius=h * 0.045, fill=person,
    )
    # 열쇠 구멍
    d.ellipse(
        [cx - h * 0.035, body_top + body_h * 0.28, cx + h * 0.035, body_top + body_h * 0.28 + h * 0.07],
        fill=shield,
    )
    return canvas


def icon_full(size: int = 1024) -> Image.Image:
    canvas = gradient(size * S, GREEN_TOP, GREEN_BOTTOM)
    draw_glyph(canvas, (size * S / 2, size * S / 2), size * S * 0.52)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_foreground(size: int = 1024) -> Image.Image:
    canvas = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    draw_glyph(canvas, (size * S / 2, size * S / 2), size * S * 0.42)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_background(size: int = 1024) -> Image.Image:
    return gradient(size * S, GREEN_TOP, GREEN_BOTTOM).resize((size, size), Image.LANCZOS)


def splash(size: int = 2732, dark: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (BG_DARK if dark else BG_LIGHT) + (255,))
    if dark:
        draw_glyph(canvas, (size / 2, size / 2), size * 0.10,
                   shield=(255, 255, 255, 255), person=(20, 23, 21, 255))
    else:
        draw_glyph(canvas, (size / 2, size / 2), size * 0.10,
                   shield=GREEN_BOTTOM + (255,), person=(255, 255, 255, 255))
    return canvas


def feature_graphic() -> Image.Image:
    w, h = 1024, 500
    canvas = gradient(max(w, h), GREEN_TOP, GREEN_BOTTOM).resize((w, h), Image.LANCZOS)
    glyph_canvas = Image.new("RGBA", (h, h), (0, 0, 0, 0))
    draw_glyph(glyph_canvas, (h / 2, h / 2), h * 0.46)
    canvas.alpha_composite(glyph_canvas, (w - h + 40, 0))

    d = ImageDraw.Draw(canvas)
    max_w = 520

    def fit(text, start, min_size=18):
        size = start
        while size > min_size:
            f = ImageFont.truetype(FONT_KR, size)
            if f.getlength(text) <= max_w:
                return f
            size -= 2
        return ImageFont.truetype(FONT_KR, min_size)

    try:
        title = fit("연락처 안전금고", 78)
        l1 = fit("지워진 전화번호를 되살려 드려요", 34)
        l2 = fit("큰 글씨 · 큰 버튼 · 카톡 백업", 30)
    except Exception:
        title = l1 = l2 = ImageFont.load_default()

    d.text((64, 132), "연락처 안전금고", font=title, fill=(255, 255, 255, 255))
    d.text((66, 252), "지워진 전화번호를 되살려 드려요", font=l1, fill=(220, 244, 231, 255))
    d.text((66, 304), "큰 글씨 · 큰 버튼 · 카톡 백업", font=l2, fill=(190, 232, 210, 255))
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
