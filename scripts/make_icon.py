"""Build the app's icons from the logo drawing.

The drawing in scripts/logo.png is the source. Its flat background is cut away, so only the
symbol is left on a transparent square, and that is written out as icon.png (the favicon
and the mark beside the name) and icon.ico (the window and the taskbar). Run it again after
changing the drawing, then rebuild the frontend:

    python scripts/make_icon.py

It needs Pillow, and only this script does: the app itself never imports it.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "logo.png"
OUT = HERE.parent / "frontend" / "public"
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
EDGE = 8  # a screenshot carries stray lines along its edges: they are not part of the drawing
NEAR = 9  # how far a pixel may stray from the background colour and still be background
MARGIN = 0.03  # air around the symbol, as a share of the square
MASTER = 1024


def cutout() -> Image.Image:
    """The symbol alone, large, on a transparent square."""
    whole = Image.open(SOURCE).convert("RGB")
    art = whole.crop((EDGE, EDGE, whole.width - EDGE, whole.height - EDGE))
    width, height = art.size
    pixels = art.load()
    ground = pixels[0, height // 2]

    def is_ground(x: int, y: int) -> bool:
        return sum(abs(a - b) for a, b in zip(pixels[x, y], ground)) <= NEAR

    # Only background that touches the border goes: the same colour inside the drawing stays.
    outside = [[False] * width for _ in range(height)]
    waiting = [(x, y) for x in range(width) for y in (0, height - 1)] + [(x, y) for y in range(height) for x in (0, width - 1)]
    while waiting:
        x, y = waiting.pop()
        if not (0 <= x < width and 0 <= y < height) or outside[y][x] or not is_ground(x, y):
            continue
        outside[y][x] = True
        waiting += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]

    alpha = Image.new("L", (width, height), 0)
    alpha.putdata([0 if outside[y][x] else 255 for y in range(height) for x in range(width)])
    art.putalpha(alpha)
    art = art.crop(alpha.getbbox())
    side = round(max(art.size) / (1 - 2 * MARGIN))
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(art, ((side - art.width) // 2, (side - art.height) // 2))
    # Scaled with colour weighted by coverage, so the cut edge carries none of the old background.
    return square.convert("RGBa").resize((MASTER, MASTER), Image.Resampling.LANCZOS)


def render(master: Image.Image, size: int) -> bytes:
    """Straight-alpha RGBA rows, top to bottom."""
    return master.resize((size, size), Image.Resampling.LANCZOS).convert("RGBA").tobytes()


def png(size: int, rgba: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + rgba[row * size * 4 : (row + 1) * size * 4] for row in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def bitmap(size: int, rgba: bytes) -> bytes:
    """A 32-bit icon bitmap: bottom-up BGRA rows, then an empty 1-bit mask."""
    rows = []
    for row in reversed(range(size)):
        line = rgba[row * size * 4 : (row + 1) * size * 4]
        rows.append(b"".join(line[i + 2 : i + 3] + line[i + 1 : i + 2] + line[i : i + 1] + line[i + 3 : i + 4] for i in range(0, len(line), 4)))
    mask = bytes(((size + 31) // 32) * 4) * size
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + b"".join(rows) + mask


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    master = cutout()
    images = []
    for size in SIZES:
        rgba = render(master, size)
        if size == 256:
            (OUT / "icon.png").write_bytes(png(size, rgba))
        images.append((size, png(size, rgba) if size == 256 else bitmap(size, rgba)))
    directory = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    body = b""
    for size, data in images:
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    (OUT / "icon.ico").write_bytes(directory + body)
    print(f"icon.png and icon.ico written to {OUT}")


if __name__ == "__main__":
    main()
