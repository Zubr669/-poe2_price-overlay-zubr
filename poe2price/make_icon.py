"""Draw the high-contrast tray mark used by the overlay."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def draw_mark(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    inset = max(1, size // 16)
    # Near-black tile so the gold mark stays readable on a light or dark tray.
    draw.rounded_rectangle(
        (0, 0, size - 1, size - 1),
        radius=max(2, size // 6),
        fill=(18, 14, 10, 255),
    )
    ring = max(2, size // 8)
    draw.ellipse(
        (inset, inset, size - 1 - inset, size - 1 - inset),
        fill=(255, 196, 48, 255),
        outline=(255, 236, 170, 255),
        width=max(1, size // 16),
    )
    inner = inset + ring
    draw.ellipse(
        (inner, inner, size - 1 - inner, size - 1 - inner),
        fill=(18, 14, 10, 255),
    )
    # A thick P, drawn as blocks so it stays sharp at 16 px.
    stem_w = max(2, size // 6)
    left = size // 2 - stem_w
    top = inner + max(1, size // 10)
    bottom = size - inner - max(1, size // 10)
    gold = (255, 214, 74, 255)
    draw.rectangle((left, top, left + stem_w, bottom), fill=gold)
    bowl_h = max(stem_w + 1, (bottom - top) // 2)
    draw.rectangle((left, top, left + stem_w * 2 + size // 10, top + stem_w), fill=gold)
    draw.rectangle(
        (left + stem_w + size // 12, top, left + stem_w * 2 + size // 10, top + bowl_h),
        fill=gold,
    )
    draw.rectangle(
        (left, top + bowl_h - stem_w, left + stem_w * 2 + size // 10, top + bowl_h),
        fill=gold,
    )
    return image


def write_icons(folder: Path) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    png = folder / "tray-icon.png"
    ico = folder / "tray-icon.ico"
    mark32 = draw_mark(32)
    mark16 = draw_mark(16)
    mark32.save(png)
    # Pillow writes every requested size from this source image.
    mark32.save(ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    return png, ico


if __name__ == "__main__":
    write_icons(Path(__file__).resolve().parent.parent / "assets")
