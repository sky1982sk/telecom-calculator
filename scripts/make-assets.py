#!/usr/bin/env python3
"""통신비 계산기 앱 아이콘·스플래시·스토어 이미지를 만든다.

`assets/` 폴더의 결과물은 `npx @capacitor/assets generate --android` 가 그대로 읽어
안드로이드 런처 아이콘(적응형 포함)과 스플래시로 변환한다.

    python3 scripts/make-assets.py

만들어지는 파일
  assets/icon.png            1024×1024  대표 아이콘(스토어·PWA 공용)
  assets/icon-only.png       1024×1024  안드로이드 레거시 아이콘 원본
  assets/icon-foreground.png 1024×1024  적응형 아이콘 앞면(투명, 안전영역 안)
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

BLUE_TOP = (59, 130, 246)     # #3b82f6
BLUE_BOTTOM = (29, 78, 216)   # #1d4ed8
BG_LIGHT = (244, 247, 251)    # #f4f7fb
BG_DARK = (10, 17, 32)        # #0a1120
FONT_KR = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"


def gradient(size: int, c1, c2) -> Image.Image:
    """대각선 그라데이션 배경."""
    small = 192
    base = Image.new("RGB", (small, small))
    px = base.load()
    for y in range(small):
        for x in range(small):
            t = (x / small) * 0.6 + (y / small) * 0.4
            px[x, y] = tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return base.resize((size, size), Image.BICUBIC).convert("RGBA")


def draw_glyph(canvas: Image.Image, center, size: float, color=(255, 255, 255), alpha=(0.55, 0.8, 1.0)):
    """휴대폰 윤곽 + 상승 막대. `size` 는 글리프의 폭(px)이고 높이는 그 2배다."""
    d = ImageDraw.Draw(canvas)
    cx, cy = center
    k = size / 360.0                      # 기본 설계폭 360 기준 배율
    left, top = cx - 180 * k, cy - 360 * k
    stroke = max(1, round(44 * k))

    # 휴대폰 본체
    d.rounded_rectangle(
        [left, top, left + 360 * k, top + 720 * k],
        radius=86 * k, outline=color + (255,), width=stroke,
    )
    # 스피커
    d.rounded_rectangle(
        [left + 130 * k, top + 52 * k, left + 230 * k, top + 74 * k],
        radius=11 * k, fill=color + (255,),
    )

    # 상승 막대 3개 (요금 비교)
    bar_w, gap = 56 * k, 34 * k
    base_y = top + 608 * k
    heights = [132 * k, 202 * k, 272 * k]
    total_w = bar_w * 3 + gap * 2
    x = cx - total_w / 2
    for h, a in zip(heights, alpha):
        d.rounded_rectangle(
            [x, base_y - h, x + bar_w, base_y],
            radius=bar_w / 2.4, fill=color + (round(255 * a),),
        )
        x += bar_w + gap

    return canvas


def icon_full(size: int = 1024) -> Image.Image:
    canvas = gradient(size * S, BLUE_TOP, BLUE_BOTTOM)
    draw_glyph(canvas, (size * S / 2, size * S / 2), size * S * 0.345)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_foreground(size: int = 1024) -> Image.Image:
    canvas = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    draw_glyph(canvas, (size * S / 2, size * S / 2), size * S * 0.28)
    return canvas.resize((size, size), Image.LANCZOS)


def icon_background(size: int = 1024) -> Image.Image:
    return gradient(size * S, BLUE_TOP, BLUE_BOTTOM).resize((size, size), Image.LANCZOS)


def splash(size: int = 2732, dark: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (BG_DARK if dark else BG_LIGHT) + (255,))
    glyph_color = (255, 255, 255) if dark else BLUE_BOTTOM
    draw_glyph(canvas, (size / 2, size / 2), size * 0.075, color=glyph_color)
    return canvas


def feature_graphic() -> Image.Image:
    w, h = 1024, 500
    canvas = gradient(max(w, h), BLUE_TOP, BLUE_BOTTOM).resize((w, h), Image.LANCZOS)
    # 오른쪽에 아이콘 (글자와 겹치지 않게 오른쪽 끝에 붙인다)
    glyph_canvas = Image.new("RGBA", (h, h), (0, 0, 0, 0))
    draw_glyph(glyph_canvas, (h / 2, h / 2), h * 0.30)
    canvas.alpha_composite(glyph_canvas, (w - h + 50, 0))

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
        title = fit("통신비 계산기", 82)
        l1 = fit("휴대폰·인터넷 요금 한 번에", 34)
        l2 = fit("공시 vs 선약 · 위약금 · 실체감가", 30)
    except Exception:
        title = l1 = l2 = ImageFont.load_default()

    d.text((72, 132), "통신비 계산기", font=title, fill=(255, 255, 255, 255))
    d.text((74, 254), "휴대폰·인터넷 요금 한 번에", font=l1, fill=(219, 234, 254, 255))
    d.text((74, 306), "공시 vs 선약 · 위약금 · 실체감가", font=l2, fill=(191, 219, 254, 255))
    return canvas


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    STORE.mkdir(exist_ok=True)

    outputs = {}

    def save(img: Image.Image, path: Path) -> None:
        img.convert("RGB") if path.name.startswith(("splash", "feature", "icon-background")) else None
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
