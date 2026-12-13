"""Unit tests for image/text conversion and C header formatting."""

from pathlib import Path

import pytest
from PIL import Image

from esp32_label_gen.converter import (
    format_c_header,
    image_to_mono_bytes,
    load_and_resize_image,
    render_text_image,
    sanitize_c_identifier,
)


def test_sanitize_c_identifier():
    assert sanitize_c_identifier("my-label 01") == "my_label_01"
    assert sanitize_c_identifier("123icon") == "_123icon"
    assert sanitize_c_identifier("   ") == "label_bitmap"


def test_image_to_mono_bytes_msb_packing():
    img = Image.new("L", (8, 2), color=255)
    px = img.load()
    for x in (0, 2, 4, 6):
        px[x, 0] = 0
    for x in range(4):
        px[x, 1] = 0

    data, w, h, wb = image_to_mono_bytes(img, threshold=128, dither=False)
    assert (w, h, wb) == (8, 2, 1)
    assert data == bytes([0xAA, 0xF0])


def test_image_to_mono_bytes_invert_and_padding():
    img = Image.new("L", (10, 1), color=0)
    data, w, h, wb = image_to_mono_bytes(img)
    assert (w, h, wb) == (10, 1, 2)
    assert data == bytes([0xFF, 0xC0])

    inv_data, _, _, _ = image_to_mono_bytes(img, invert=True)
    assert inv_data == bytes([0x00, 0x00])


def test_dithering_produces_mixed_pattern_on_gray():
    gray = Image.new("L", (32, 16), color=128)
    data, w, h, wb = image_to_mono_bytes(gray, dither=True)
    assert len(data) == wb * h
    assert any(b != 0x00 for b in data)
    assert any(b != 0xFF for b in data)


def test_render_text_image_draws_ink():
    img = render_text_image("ESP32-S3", width=128, height=64)
    assert img.size == (128, 64)
    data, _, _, _ = image_to_mono_bytes(img)
    assert any(b != 0 for b in data)


def test_load_and_resize_image_modes(tmp_path: Path):
    src = tmp_path / "sample.png"
    Image.new("RGB", (100, 50), color=(0, 0, 0)).save(src)

    auto_h = load_and_resize_image(src, width=40, height=None)
    assert auto_h.size == (40, 20)

    contained = load_and_resize_image(src, width=40, height=40, fit="contain")
    assert contained.size == (40, 40)


def test_format_c_header_structure():
    header = format_c_header(bytes([0xAA, 0x55]), width=8, height=2, name="demo-logo")
    assert "#ifndef DEMO_LOGO_H" in header
    assert "#define DEMO_LOGO_WIDTH       8" in header
    assert "#define DEMO_LOGO_HEIGHT      2" in header
    assert "#define DEMO_LOGO_WIDTH_BYTES 1" in header
    assert "#define DEMO_LOGO_SIZE        2" in header
    assert "PROGMEM const uint8_t demo_logo[2] = {" in header
    assert "0xAA, 0x55" in header
    assert "#endif // DEMO_LOGO_H" in header


def test_invalid_threshold_raises():
    img = Image.new("L", (8, 8), color=255)
    with pytest.raises(ValueError):
        image_to_mono_bytes(img, threshold=300)
