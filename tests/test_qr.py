"""Unit tests for the pure-Python QR generator."""

import pytest

from esp32_label_gen.qr import MAX_QR_BYTES, generate_qr_matrix, render_qr_image


def test_qr_version_sizing():
    m1 = generate_qr_matrix("ESP32")
    assert len(m1) == 21
    assert all(len(row) == 21 for row in m1)

    m2 = generate_qr_matrix("ESP32-LABEL-GEN-QR-TEST-12345")
    assert len(m2) == 25


def test_qr_finder_pattern_top_left():
    m = generate_qr_matrix("HELLO")
    for i in range(7):
        assert m[0][i] == 1
        assert m[6][i] == 1
        assert m[i][0] == 1
        assert m[i][6] == 1
    assert m[1][1] == 0
    assert m[3][3] == 1


def test_qr_empty_and_oversized_raise():
    with pytest.raises(ValueError, match="empty"):
        generate_qr_matrix("")

    with pytest.raises(ValueError, match="too long"):
        generate_qr_matrix("A" * (MAX_QR_BYTES + 1))


def test_render_qr_image_dimensions_and_contrast():
    img = render_qr_image("https://github.com/Mahmut2749/esp32-etiket", width=128, height=128)
    assert img.size == (128, 128)
    assert img.mode == "L"
    colors = set(img.getdata())
    assert 0 in colors and 255 in colors
