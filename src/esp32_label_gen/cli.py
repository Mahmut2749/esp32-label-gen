"""Command-line interface for esp32-label-gen."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .converter import (
    format_c_header,
    image_to_mono_bytes,
    load_and_resize_image,
    render_text_image,
)
from .qr import render_qr_image


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="esp32-label-gen",
        description=(
            "Convert text, QR codes, or PNG/JPG images into 1-bit monochrome "
            "PROGMEM C header bitmaps for ESP32 displays and thermal printers."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="Text string to render onto the label bitmap.")
    source.add_argument("--qr", help="UTF-8 payload to encode as a QR code (max 106 bytes).")
    source.add_argument("--image", help="Path to an input PNG/JPG image file.")

    parser.add_argument(
        "--width",
        type=int,
        default=384,
        help="Output bitmap width in pixels (default: 384, standard 48mm 203 DPI printer).",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=None,
        help="Output bitmap height in pixels (default: 240 for text/QR, proportional for images).",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=128,
        help="Binarization threshold 0-255 when --dither is not set (default: 128).",
    )
    parser.add_argument(
        "--dither",
        action="store_true",
        help="Apply Floyd-Steinberg dithering instead of hard thresholding.",
    )
    parser.add_argument(
        "--invert",
        action="store_true",
        help="Invert black and white pixels.",
    )
    parser.add_argument(
        "--name",
        default="label_bitmap",
        help="C array identifier name (default: label_bitmap).",
    )
    parser.add_argument(
        "--font",
        default=None,
        help="Optional path to a .ttf/.otf font file (used with --text).",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=None,
        help="Optional font size in pixels (used with --text).",
    )
    parser.add_argument(
        "--align",
        choices=("left", "center", "right"),
        default="center",
        help="Text alignment (default: center, used with --text).",
    )
    parser.add_argument(
        "--fit",
        choices=("contain", "cover", "stretch"),
        default="contain",
        help="Image resize mode when --height is set (default: contain, used with --image).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output C header file path (prints to stdout if omitted).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.text is not None:
            height = args.height if args.height is not None else 240
            img = render_text_image(
                args.text,
                width=args.width,
                height=height,
                font_path=args.font,
                font_size=args.font_size,
                align=args.align,
            )
            source_desc = "text"
        elif args.qr is not None:
            height = args.height if args.height is not None else 240
            img = render_qr_image(args.qr, width=args.width, height=height)
            source_desc = "qr"
        else:
            img_path = Path(args.image)
            if not img_path.is_file():
                parser.error(f"Input image not found: {img_path}")
            img = load_and_resize_image(
                img_path,
                width=args.width,
                height=args.height,
                fit=args.fit,
            )
            source_desc = img_path.name

        mono_bytes, w, h, _ = image_to_mono_bytes(
            img,
            threshold=args.threshold,
            dither=args.dither,
            invert=args.invert,
        )
        header = format_c_header(
            mono_bytes,
            width=w,
            height=h,
            name=args.name,
            source_desc=source_desc,
        )
    except ValueError as exc:
        parser.error(str(exc))

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(header, encoding="utf-8")
    else:
        sys.stdout.write(header)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
