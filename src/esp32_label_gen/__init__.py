"""esp32-label-gen: 1-bit monochrome C header generator for ESP32 displays and printers."""

__version__ = "1.0.0"

from .converter import (
    binarize_image,
    format_c_header,
    image_to_mono_bytes,
    load_and_resize_image,
    render_text_image,
)
from .qr import generate_qr_matrix, render_qr_image

__all__ = [
    "__version__",
    "binarize_image",
    "format_c_header",
    "generate_qr_matrix",
    "image_to_mono_bytes",
    "load_and_resize_image",
    "render_qr_image",
    "render_text_image",
]
