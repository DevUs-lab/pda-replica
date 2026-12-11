"""Render the LinkBridge application icon into PNG sizes.

Run from the repository root:

    python scripts/render_icon.py

Requires Pillow (development only). The generated PNGs are committed under
``linkbridge/assets`` so the application does not need Pillow at runtime.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SCALE = 8
SIZE = 128 * SCALE
ASSETS = Path(__file__).resolve().parent.parent / "linkbridge" / "assets"
PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
ANDROID_RES = Path(__file__).resolve().parent.parent / "android" / "res"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def _mix(start: tuple[int, int, int], end: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a + (b - a) * t) for a, b in zip(start, end))


def _background() -> Image.Image:
    top = (8, 20, 38)
    bottom = (18, 56, 110)
    column = Image.new("RGB", (1, SIZE))
    pixels = column.load()
    for y in range(SIZE):
        pixels[0, y] = _mix(top, bottom, y / (SIZE - 1))
    gradient = column.resize((SIZE, SIZE))

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [6 * SCALE, 6 * SCALE, 122 * SCALE, 122 * SCALE],
        radius=26 * SCALE,
        fill=255,
    )
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    image.paste(gradient, (0, 0), mask)
    return image


def _bridge(image: Image.Image) -> None:
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        [16 * SCALE, 34 * SCALE, 112 * SCALE, 112 * SCALE],
        fill=(34, 130, 220, 55),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(10 * SCALE))
    image.alpha_composite(glow)

    draw = ImageDraw.Draw(image)

    # Suspension arch: endpoint (27, 84), apex y = 48.
    points = []
    for step in range(101):
        t = step / 100
        x = 27 + 74 * t
        y = 84 - 144 * t * (1 - t)
        points.append((x * SCALE, y * SCALE))
    draw.line(points, fill=(34, 211, 238, 255), width=7 * SCALE, joint="curve")

    # Vertical hangers.
    for t in (0.25, 0.5, 0.75):
        x = 27 + 74 * t
        y = 84 - 144 * t * (1 - t)
        draw.line(
            [(x * SCALE, y * SCALE), (x * SCALE, 84 * SCALE)],
            fill=(125, 211, 252, 230),
            width=round(2.4 * SCALE),
        )

    # Towers.
    for left in (27, 94):
        draw.rounded_rectangle(
            [left * SCALE, 48 * SCALE, (left + 7) * SCALE, 88 * SCALE],
            radius=round(3.5 * SCALE),
            fill=(96, 165, 250, 255),
        )

    # Deck.
    draw.rounded_rectangle(
        [18 * SCALE, 84 * SCALE, 110 * SCALE, 94 * SCALE],
        radius=5 * SCALE,
        fill=(232, 241, 255, 255),
    )

    # Connection nodes at both ends.
    for x, color in ((27, (34, 211, 238, 255)), (101, (96, 165, 250, 255))):
        draw.ellipse(
            [(x - 4.5) * SCALE, 84.5 * SCALE, (x + 4.5) * SCALE, 93.5 * SCALE],
            fill=color,
        )

    # Subtle inner border.
    draw.rounded_rectangle(
        [6 * SCALE, 6 * SCALE, 122 * SCALE, 122 * SCALE],
        radius=26 * SCALE,
        outline=(255, 255, 255, 32),
        width=round(1.2 * SCALE),
    )


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = _background()
    _bridge(master)

    for size in SIZES:
        resized = master.resize((size, size), Image.LANCZOS)
        resized.save(ASSETS / f"linkbridge-{size}.png", optimize=True)
        print(f"wrote linkbridge/assets/linkbridge-{size}.png")

    master.resize((512, 512), Image.LANCZOS).save(
        ASSETS / "linkbridge.png", optimize=True
    )
    print("wrote linkbridge/assets/linkbridge.png")

    PACKAGING.mkdir(parents=True, exist_ok=True)
    master.resize((256, 256), Image.LANCZOS).save(
        PACKAGING / "linkbridge.ico",
        sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)],
    )
    print("wrote packaging/linkbridge.ico")

    # The tray icon loads its .ico from the package data at runtime.
    master.resize((256, 256), Image.LANCZOS).save(
        ASSETS / "linkbridge.ico",
        sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)],
    )
    print("wrote linkbridge/assets/linkbridge.ico")

    for density, size in (
        ("mdpi", 48),
        ("hdpi", 72),
        ("xhdpi", 96),
        ("xxhdpi", 144),
        ("xxxhdpi", 192),
    ):
        target = ANDROID_RES / f"mipmap-{density}"
        target.mkdir(parents=True, exist_ok=True)
        master.resize((size, size), Image.LANCZOS).save(
            target / "ic_launcher.png", optimize=True
        )
        print(f"wrote android/res/mipmap-{density}/ic_launcher.png")


if __name__ == "__main__":
    main()
