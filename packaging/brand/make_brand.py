"""Génère tous les visuels de marque d'Agora.

Le logo est un « A » géométrique sur un carré arrondi dégradé violet → turquoise :
deux jambes qui convergent vers un même sommet, comme les IA du conseil qui
convergent vers une réponse. Même géométrie en SVG (navigateur) et en Pillow (PNG, ICO).

    python packaging/brand/make_brand.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "agora" / "web"
DOCS = ROOT / "docs"
WINDOWS = ROOT / "packaging" / "windows"
ANDROID = ROOT / "packaging" / "android" / "resources"
ANDROID_RES = ANDROID / "android"

ICON_DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
FOREGROUND_DENSITIES = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}
SPLASHES = {
    "drawable/splash.png": (480, 320),
    "drawable-land-mdpi/splash.png": (480, 320),
    "drawable-land-hdpi/splash.png": (800, 480),
    "drawable-land-xhdpi/splash.png": (1280, 720),
    "drawable-land-xxhdpi/splash.png": (1600, 960),
    "drawable-land-xxxhdpi/splash.png": (1920, 1280),
    "drawable-port-mdpi/splash.png": (320, 480),
    "drawable-port-hdpi/splash.png": (480, 800),
    "drawable-port-xhdpi/splash.png": (720, 1280),
    "drawable-port-xxhdpi/splash.png": (960, 1600),
    "drawable-port-xxxhdpi/splash.png": (1280, 1920),
}
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

FINAL = 512
K = 8
S = FINAL * K

STOPS = [(0.0, (138, 92, 255)), (0.45, (109, 91, 240)), (1.0, (43, 201, 196))]
INK = (10, 11, 17)
MUTED = (154, 163, 192)

FOOT_LEFT = (146, 408)
FOOT_RIGHT = (366, 408)
APEX = (256, 162)
STROKE = 44
BAR = (186, 300, 326, 344)

MARK_SVG = """  <g stroke="#ffffff" stroke-width="44" stroke-linecap="round">
    <line x1="146" y1="408" x2="256" y2="162"/>
    <line x1="366" y1="408" x2="256" y2="162"/>
  </g>
  <rect x="186" y="300" width="140" height="44" rx="22" fill="#ffffff"/>"""

SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="Agora">
  <defs>
    <linearGradient id="agora-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#8a5cff"/>
      <stop offset=".45" stop-color="#6d5bf0"/>
      <stop offset="1" stop-color="#2bc9c4"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="114" fill="url(#agora-bg)"/>
{MARK_SVG}
</svg>
"""

LOCKUP_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 360" role="img" aria-label="Agora, les IA reunies">
  <defs>
    <linearGradient id="agora-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#8a5cff"/>
      <stop offset=".45" stop-color="#6d5bf0"/>
      <stop offset="1" stop-color="#2bc9c4"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="360" fill="#0a0b11"/>
  <g transform="translate(44 44) scale(.53125)">
    <rect width="512" height="512" rx="114" fill="url(#agora-bg)"/>
{MARK_SVG}
  </g>
  <text x="356" y="150" fill="#9aa3c0" font-family="Inter, Segoe UI, system-ui, sans-serif" font-size="38" letter-spacing="3">LES IA REUNIES</text>
  <text x="352" y="264" fill="#ffffff" font-family="Inter, Segoe UI, system-ui, sans-serif" font-size="150" font-weight="700">Agora</text>
  <text x="362" y="320" fill="#78809c" font-family="Inter, Segoe UI, system-ui, sans-serif" font-size="30">Un seul endroit pour toutes tes IA, en local comme en ligne.</text>
  <path fill="#ffffff" fill-opacity=".9" d="M733 118l7 20 20 7-20 7-7 20-7-20-20-7 20-7z"/>
</svg>
"""


def sample(t: float) -> tuple[int, int, int]:
    t = min(1.0, max(0.0, t))
    for index in range(len(STOPS) - 1):
        start, color_a = STOPS[index]
        end, color_b = STOPS[index + 1]
        if start <= t <= end:
            local = (t - start) / (end - start)
            return tuple(round(color_a[i] + (color_b[i] - color_a[i]) * local) for i in range(3))
    return STOPS[-1][1]


def gradient(size: int = S) -> Image.Image:
    img = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(img)
    for offset in range(-size, 2 * size, 2):
        t = ((offset + size) / (3 * size)) ** 1.15
        draw.line([(offset, 0), (offset - size, size)], fill=sample(t), width=3)
    return img


def squircle_mask(size: int = S, ratio: float = 0.2237) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * ratio), fill=255
    )
    return mask


def mark_layer(scale: float = 1.0, size: int = S) -> Image.Image:
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    factor = size / FINAL

    def point(x: float, y: float) -> tuple[float, float]:
        return (
            size / 2 + (x - FINAL / 2) * scale * factor,
            size / 2 + (y - FINAL / 2) * scale * factor,
        )

    width = STROKE * factor * scale
    radius = width / 2
    apex = point(*APEX)
    for foot in (FOOT_LEFT, FOOT_RIGHT):
        start = point(*foot)
        draw.line([start, apex], fill=(255, 255, 255, 255), width=round(width))
        draw.ellipse(
            (start[0] - radius, start[1] - radius, start[0] + radius, start[1] + radius),
            fill=(255, 255, 255, 255),
        )
    draw.ellipse(
        (apex[0] - radius, apex[1] - radius, apex[0] + radius, apex[1] + radius),
        fill=(255, 255, 255, 255),
    )
    left, top = point(BAR[0], BAR[1])
    right, bottom = point(BAR[2], BAR[3])
    draw.rounded_rectangle(
        (left, top, right, bottom), radius=22 * factor * scale, fill=(255, 255, 255, 255)
    )
    return layer


def icon(maskable: bool = False) -> Image.Image:
    background = gradient(S).convert("RGBA")
    if maskable:
        background.putalpha(Image.new("L", (S, S), 255))
    else:
        background.putalpha(squircle_mask())

    layer = mark_layer(scale=0.62 if maskable else 1.0)
    layer.putalpha(
        Image.composite(layer.getchannel("A"), Image.new("L", (S, S), 0), background.getchannel("A"))
    )
    background.alpha_composite(layer)
    return background.resize((FINAL, FINAL), Image.LANCZOS)


def spark(draw: ImageDraw.ImageDraw, cx: float, cy: float, outer: float, inner: float) -> None:
    draw.polygon(
        [
            (cx, cy - outer),
            (cx + inner * 0.6, cy - inner * 0.6),
            (cx + outer, cy),
            (cx + inner * 0.6, cy + inner * 0.6),
            (cx, cy + outer),
            (cx - inner * 0.6, cy + inner * 0.6),
            (cx - outer, cy),
            (cx - inner * 0.6, cy - inner * 0.6),
        ],
        fill=(255, 255, 255, 235),
    )


def fit_font(draw: ImageDraw.ImageDraw, text: str, path: str, size: int, max_width: float):
    """Réduit la taille de police jusqu'à ce que le texte tienne dans max_width."""
    while size > 8:
        font = ImageFont.truetype(path, size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return ImageFont.truetype(path, 8)


def lockup(scale: int = 2) -> Image.Image:
    width, height = 1200, 360
    canvas = Image.new("RGBA", (width * scale, height * scale), INK + (255,))
    canvas.alpha_composite(icon().resize((272 * scale, 272 * scale), Image.LANCZOS), (44 * scale, 44 * scale))

    bold_path = str(FONT_DIR / "DejaVuSans-Bold.ttf")
    regular_path = str(FONT_DIR / "DejaVuSans.ttf")
    draw = ImageDraw.Draw(canvas)
    box_left = 356 * scale
    box_width = (width - 356 - 56) * scale

    tag = fit_font(draw, "LES IA RÉUNIES", regular_path, 38 * scale, box_width)
    title = fit_font(draw, "Agora", bold_path, 120 * scale, box_width * 0.7)
    claim = fit_font(
        draw, "Un seul endroit pour toutes tes IA, en local comme en ligne.", regular_path, 28 * scale, box_width
    )

    draw.text((box_left, 96 * scale), "LES IA RÉUNIES", font=tag, fill=MUTED + (255,))
    draw.text((box_left - 6 * scale, 138 * scale), "Agora", font=title, fill=(255, 255, 255, 255))
    word_width = draw.textlength("Agora", font=title)
    spark(draw, box_left + word_width + 26 * scale, 176 * scale, 24 * scale, 7 * scale)
    draw.text(
        (box_left + 4 * scale, 316 * scale),
        "Un seul endroit pour toutes tes IA, en local comme en ligne.",
        font=claim,
        fill=(124, 132, 160, 255),
    )
    return canvas.resize((width, height), Image.LANCZOS)


def round_icon(size: int) -> Image.Image:
    square = icon().resize((size * 4, size * 4), Image.LANCZOS)
    mask = Image.new("L", square.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, square.size[0] - 1, square.size[1] - 1), fill=255)
    square.putalpha(Image.composite(square.getchannel("A"), Image.new("L", square.size, 0), mask))
    return square.resize((size, size), Image.LANCZOS)


def foreground(size: int) -> Image.Image:
    """Calque adaptatif Android : le A seul, sur fond transparent."""
    layer = mark_layer(scale=0.58, size=size * 4)
    return layer.resize((size, size), Image.LANCZOS)


def splash(width: int, height: int) -> Image.Image:
    canvas = Image.new("RGBA", (width * 2, height * 2), INK + (255,))
    size = int(min(width, height) * 0.42) * 2
    canvas.alpha_composite(icon().resize((size, size), Image.LANCZOS), ((width * 2 - size) // 2, (height * 2 - size) // 2))
    return canvas.resize((width, height), Image.LANCZOS)


def android_assets() -> None:
    for density, size in ICON_DENSITIES.items():
        folder = ANDROID_RES / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        icon().resize((size, size), Image.LANCZOS).save(folder / "ic_launcher.png")
        round_icon(size).save(folder / "ic_launcher_round.png")
    for density, size in FOREGROUND_DENSITIES.items():
        folder = ANDROID_RES / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        foreground(size).save(folder / "ic_launcher_foreground.png")
    values = ANDROID_RES / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        '    <color name="ic_launcher_background">#6D5BF0</color>\n</resources>\n',
        encoding="utf-8",
    )
    for name, (width, height) in SPLASHES.items():
        target = ANDROID_RES / name
        target.parent.mkdir(parents=True, exist_ok=True)
        splash(width, height).save(target)


def main() -> None:
    for folder in (WEB, DOCS, WINDOWS, ANDROID):
        folder.mkdir(parents=True, exist_ok=True)

    base = icon()
    (WEB / "icon.svg").write_text(SVG, encoding="utf-8")
    base.resize((512, 512), Image.LANCZOS).save(WEB / "icon-512.png")
    base.resize((192, 192), Image.LANCZOS).save(WEB / "icon-192.png")
    base.resize((32, 32), Image.LANCZOS).save(WEB / "favicon-32.png")
    icon(maskable=True).save(WEB / "icon-maskable-512.png")

    www = ROOT / "packaging" / "android" / "www"
    www.mkdir(parents=True, exist_ok=True)
    (www / "icon.svg").write_text(SVG, encoding="utf-8")

    base.save(
        WINDOWS / "agora.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    base.resize((512, 512), Image.LANCZOS).save(ANDROID / "icon.png")
    android_assets()

    (DOCS / "logo.svg").write_text(LOCKUP_SVG, encoding="utf-8")
    lockup().save(DOCS / "logo.png")
    base.resize((256, 256), Image.LANCZOS).save(DOCS / "mark.png")
    print("visuels générés")


if __name__ == "__main__":
    main()
