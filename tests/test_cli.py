"""End-to-end CLI tests for esp32-label-gen."""

from pathlib import Path

from PIL import Image

from esp32_label_gen.cli import main


def test_cli_text_to_file(tmp_path: Path):
    out = tmp_path / "text_label.h"
    rc = main(
        [
            "--text",
            "ESP32-S3",
            "--width",
            "128",
            "--height",
            "64",
            "--name",
            "boot_banner",
            "--output",
            str(out),
        ]
    )
    assert rc == 0
    content = out.read_text(encoding="utf-8")
    assert "PROGMEM const uint8_t boot_banner[1024] = {" in content
    assert "#define BOOT_BANNER_WIDTH       128" in content
    assert "#define BOOT_BANNER_HEIGHT      64" in content


def test_cli_qr_to_stdout(capsys):
    rc = main(["--qr", "https://github.com/Mahmut2749/esp32-etiket", "--width", "64", "--height", "64"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "PROGMEM const uint8_t label_bitmap[512] = {" in captured.out
    assert "#define LABEL_BITMAP_WIDTH       64" in captured.out


def test_cli_image_with_dither(tmp_path: Path):
    img_path = tmp_path / "photo.png"
    out_path = tmp_path / "photo.h"
    img = Image.new("L", (64, 32))
    px = img.load()
    for y in range(32):
        for x in range(64):
            px[x, y] = int((x / 63) * 255)
    img.save(img_path)

    rc = main(
        [
            "--image",
            str(img_path),
            "--width",
            "32",
            "--height",
            "16",
            "--dither",
            "--name",
            "grad_img",
            "--output",
            str(out_path),
        ]
    )
    assert rc == 0
    content = out_path.read_text(encoding="utf-8")
    assert "PROGMEM const uint8_t grad_img[64] = {" in content
