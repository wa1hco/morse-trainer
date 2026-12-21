# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw the Morse Trainer icon. Run this to regenerate the PNG."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    rows = b"".join(b"\x00" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(rows, 9))
    png += _chunk(b"IEND", b"")
    path.write_bytes(png)


def _blend(buf: bytearray, size: int, x: int, y: int, color: tuple[int, int, int, int]) -> None:
    if not (0 <= x < size and 0 <= y < size):
        return
    i = (y * size + x) * 4
    sr, sg, sb, sa = color
    if sa >= 255:
        buf[i : i + 4] = bytes((sr, sg, sb, 255))
        return
    dr, dg, db, da = buf[i : i + 4]
    alpha = sa / 255
    inv = 1 - alpha
    buf[i] = int(sr * alpha + dr * inv)
    buf[i + 1] = int(sg * alpha + dg * inv)
    buf[i + 2] = int(sb * alpha + db * inv)
    buf[i + 3] = int(min(255, sa + da * inv))


def _rounded_rect(buf, size, radius, color) -> None:
    r2 = radius * radius
    for y in range(size):
        for x in range(size):
            dx = 0
            dy = 0
            if x < radius and y < radius:
                dx, dy = radius - x, radius - y
            elif x >= size - radius and y < radius:
                dx, dy = x - (size - radius - 1), radius - y
            elif x < radius and y >= size - radius:
                dx, dy = radius - x, y - (size - radius - 1)
            elif x >= size - radius and y >= size - radius:
                dx, dy = x - (size - radius - 1), y - (size - radius - 1)
            if dx * dx + dy * dy <= r2:
                _blend(buf, size, x, y, color)


def _fill_circle(buf, size, cx, cy, radius, color) -> None:
    r2 = radius * radius
    for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
        for x in range(int(cx - radius) - 1, int(cx + radius) + 2):
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if d2 <= r2:
                _blend(buf, size, x, y, color)


def _capsule(buf, size, x0, x1, cy, thickness, color) -> None:
    radius = thickness / 2
    for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
        for x in range(int(x0 - radius) - 1, int(x1 + radius) + 2):
            if x0 <= x <= x1 and abs(y - cy) <= radius:
                _blend(buf, size, x, y, color)
                continue
            if x < x0 and (x - x0) ** 2 + (y - cy) ** 2 <= radius * radius:
                _blend(buf, size, x, y, color)
            elif x > x1 and (x - x1) ** 2 + (y - cy) ** 2 <= radius * radius:
                _blend(buf, size, x, y, color)


def render(size: int = 256) -> bytes:
    scale = 4
    big = size * scale
    buf = bytearray(big * big * 4)
    _rounded_rect(buf, big, int(big * 0.22), (23, 28, 39, 255))
    # Sidetone bezel and lamp.
    _fill_circle(buf, big, big * 0.50, big * 0.38, big * 0.20, (42, 32, 14, 255))
    _fill_circle(buf, big, big * 0.50, big * 0.38, big * 0.155, (240, 162, 2, 255))
    _fill_circle(buf, big, big * 0.46, big * 0.33, big * 0.055, (255, 224, 150, 230))
    # Morse K: dah dit dah.
    y = big * 0.72
    thick = big * 0.075
    _capsule(buf, big, big * 0.16, big * 0.40, y, thick, (243, 239, 228, 255))
    _fill_circle(buf, big, big * 0.50, y, thick / 2, (243, 239, 228, 255))
    _capsule(buf, big, big * 0.60, big * 0.84, y, thick, (243, 239, 228, 255))
    out = bytearray(size * size * 4)
    area = scale * scale
    for y in range(size):
        for x in range(size):
            r = g = b = a = 0
            for dy in range(scale):
                row = (y * scale + dy) * big
                for dx in range(scale):
                    i = (row + x * scale + dx) * 4
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
                    a += buf[i + 3]
            o = (y * size + x) * 4
            out[o : o + 4] = bytes((r // area, g // area, b // area, a // area))
    return bytes(out)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    dest = root / "morse_trainer" / "resources"
    dest.mkdir(parents=True, exist_ok=True)
    rgba = render(256)
    write_png(dest / "morse-trainer.png", 256, 256, rgba)
    print(dest / "morse-trainer.png")


if __name__ == "__main__":
    main()
