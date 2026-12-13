"""Image/text rendering, 1-bit binarization, and PROGMEM C header formatting."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

_SYSTEM_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoMono-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
)


def sanitize_c_identifier(name: str) -> str:
    """Convert an arbitrary string into a valid C identifier."""
    cleaned = re.sub(r"[^0-9A-Za-z_]", "_", name.strip())
    if not cleaned:
        cleaned = "label_bitmap"
    if cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    return cleaned


def _load_font(font_path: str | None, font_size: int) -> ImageFont.ImageFont:
    if font_path:
        return ImageFont.truetype(font_path, font_size)
    for candidate in _SYSTEM_FONT_CANDIDATES:
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, font_size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=font_size)
    except TypeError:
        return ImageFont.load_default()


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines() or [""]:
        if not raw_line.strip():
            lines.append("")
            continue
        words = raw_line.split(" ")
        current = ""
        for word in words:
            trial = f"{current} {word}".strip()
            if draw.textlength(trial, font=font) <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def render_text_image(
    text: str,
    width: int,
    height: int,
    font_path: str | None = None,
    font_size: int | None = None,
    align: str = "center",
) -> Image.Image:
    """Render UTF-8 text onto a white grayscale (L) image of (width, height)."""
    if width <= 0 or height <= 0:
        raise ValueError("Width and height must be positive integers.")
    if align not in ("left", "center", "right"):
        raise ValueError("align must be 'left', 'center', or 'right'.")

    resolved_size = font_size if font_size is not None else max(12, min(48, height // 4))
    font = _load_font(font_path, resolved_size)

    img = Image.new("L", (width, height), color=255)
    draw = ImageDraw.Draw(img)
    pad_x = max(4, width // 32)
    lines = _wrap_text(draw, text, font, max_width=max(8, width - pad_x * 2))

    bbox = draw.textbbox((0, 0), "Ag", font=font)
    line_height = max(resolved_size, int((bbox[3] - bbox[1]) * 1.25))
    total_h = line_height * len(lines)
    start_y = max(2, (height - total_h) // 2)

    for idx, line in enumerate(lines):
        y = start_y + idx * line_height
        line_w = draw.textlength(line, font=font)
        if align == "center":
            x = max(pad_x, (width - line_w) / 2)
        elif align == "right":
            x = max(pad_x, width - pad_x - line_w)
        else:
            x = pad_x
        draw.text((x, y), line, fill=0, font=font)

    return img


def load_and_resize_image(
    path: str | Path,
    width: int,
    height: int | None = None,
    fit: str = "contain",
) -> Image.Image:
    """Load a raster image, composite transparency onto white, and resize."""
    if width <= 0 or (height is not None and height <= 0):
        raise ValueError("Width and height must be positive integers.")
    if fit not in ("contain", "cover", "stretch"):
        raise ValueError("fit must be 'contain', 'cover', or 'stretch'.")

    with Image.open(path) as src:
        rgba = src.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        gray = Image.alpha_composite(bg, rgba).convert("L")

    if height is None:
        ratio = gray.height / gray.width
        height = max(1, round(width * ratio))

    if fit == "stretch":
        return gray.resize((width, height), Image.Resampling.LANCZOS)
    if fit == "cover":
        return ImageOps.fit(gray, (width, height), method=Image.Resampling.LANCZOS)

    # Default: contain (preserve aspect ratio on white canvas)
    fitted = ImageOps.contain(gray, (width, height), method=Image.Resampling.LANCZOS)
    canvas = Image.new("L", (width, height), color=255)
    ox = (width - fitted.width) // 2
    oy = (height - fitted.height) // 2
    canvas.paste(fitted, (ox, oy))
    return canvas


def binarize_image(
    img: Image.Image,
    threshold: int = 128,
    dither: bool = False,
    invert: bool = False,
) -> Image.Image:
    """Convert an image to 1-bit monochrome ('1' mode, 0=black, 255=white)."""
    if not 0 <= threshold <= 255:
        raise ValueError("threshold must be between 0 and 255.")

    gray = img.convert("L")
    if invert:
        gray = ImageOps.invert(gray)

    if dither:
        return gray.convert("1", dither=Image.Dither.FLOYDSTEINBERG)

    return gray.point(lambda px: 255 if px >= threshold else 0, mode="1")


def image_to_mono_bytes(
    img: Image.Image,
    threshold: int = 128,
    dither: bool = False,
    invert: bool = False,
) -> tuple[bytes, int, int, int]:
    """Pack an image into horizontal MSB-first 1-bit bitmap bytes.

    Bit value 1 represents a black/ink pixel; bit value 0 represents white/background.
    Returns (data_bytes, width, height, width_bytes).
    """
    mono = binarize_image(img, threshold=threshold, dither=dither, invert=invert)
    width, height = mono.size
    width_bytes = (width + 7) // 8
    pixels = mono.load()

    buf = bytearray(width_bytes * height)
    for y in range(height):
        row_offset = y * width_bytes
        for x in range(width):
            if pixels[x, y] == 0:  # Black pixel -> bit 1
                buf[row_offset + (x // 8)] |= 0x80 >> (x % 8)

    return bytes(buf), width, height, width_bytes


def format_c_header(
    data: Sequence[int] | bytes,
    width: int,
    height: int,
    name: str = "label_bitmap",
    bytes_per_line: int = 12,
    source_desc: str | None = None,
) -> str:
    """Format 1-bit monochrome bytes as an ESP32-ready PROGMEM C header."""
    ident = sanitize_c_identifier(name)
    upper = ident.upper()
    guard = f"{upper}_H"
    width_bytes = (width + 7) // 8
    raw = bytes(data)

    lines = [
        f"// Generated by esp32-label-gen ({width}x{height} px, {width_bytes} bytes/row)",
    ]
    if source_desc:
        lines.append(f"// Source: {source_desc}")
    lines.extend(
        [
            f"#ifndef {guard}",
            f"#define {guard}",
            "",
            "#include <stdint.h>",
            "#if defined(ARDUINO)",
            "#include <pgmspace.h>",
            "#elif !defined(PROGMEM)",
            "#define PROGMEM",
            "#endif",
            "",
            f"#define {upper}_WIDTH       {width}",
            f"#define {upper}_HEIGHT      {height}",
            f"#define {upper}_WIDTH_BYTES {width_bytes}",
            f"#define {upper}_SIZE        {len(raw)}",
            "",
            f"PROGMEM const uint8_t {ident}[{len(raw)}] = {{",
        ]
    )

    for offset in range(0, len(raw), bytes_per_line):
        chunk = raw[offset : offset + bytes_per_line]
        hex_row = ", ".join(f"0x{b:02X}" for b in chunk)
        suffix = "," if offset + bytes_per_line < len(raw) else ""
        lines.append(f"  {hex_row}{suffix}")

    lines.extend(
        [
            "};",
            "",
            f"#endif // {guard}",
            "",
        ]
    )
    return "\n".join(lines)
