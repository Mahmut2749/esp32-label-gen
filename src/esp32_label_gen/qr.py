"""Pure-Python QR Code generator (Byte mode, ECC Level L, Versions 1-5).

Zero external dependencies beyond Pillow for optional rasterization.
"""

from __future__ import annotations

from dataclasses import dataclass
from PIL import Image

# GF(256) exponent and logarithm tables (primitive polynomial 0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


@dataclass(frozen=True)
class _QRSpec:
    version: int
    size: int
    data_codewords: int
    ec_codewords: int
    align_pos: int  # 0 for Version 1 (no alignment pattern)


# Single-block ECC Level L specifications for Versions 1 to 5
_QR_SPECS = (
    _QRSpec(version=1, size=21, data_codewords=19, ec_codewords=7, align_pos=0),
    _QRSpec(version=2, size=25, data_codewords=34, ec_codewords=10, align_pos=18),
    _QRSpec(version=3, size=29, data_codewords=55, ec_codewords=15, align_pos=22),
    _QRSpec(version=4, size=33, data_codewords=80, ec_codewords=20, align_pos=26),
    _QRSpec(version=5, size=37, data_codewords=108, ec_codewords=26, align_pos=30),
)

MAX_QR_BYTES = _QR_SPECS[-1].data_codewords - 2  # 106 UTF-8 bytes


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _reed_solomon_ec(data: list[int], ec_count: int) -> list[int]:
    gen = [1]
    for i in range(ec_count):
        nxt = [0] * (len(gen) + 1)
        for j, coeff in enumerate(gen):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, _GF_EXP[i])
        gen = nxt

    ec = [0] * ec_count
    for byte in data:
        factor = byte ^ ec[0]
        ec = ec[1:] + [0]
        if factor:
            for j in range(ec_count):
                ec[j] ^= _gf_mul(gen[j + 1], factor)
    return ec


def generate_qr_matrix(text: str) -> list[list[int]]:
    """Generate a QR code matrix (1 = black module, 0 = white module).

    Supports UTF-8 strings up to 106 bytes (Versions 1-5, ECC Level L, Mask 0).
    """
    if not text:
        raise ValueError("QR content cannot be empty.")

    raw = text.encode("utf-8")
    spec = next((s for s in _QR_SPECS if len(raw) <= s.data_codewords - 2), None)
    if spec is None:
        raise ValueError(
            f"QR content too long ({len(raw)} bytes). Maximum supported is {MAX_QR_BYTES} bytes."
        )

    # Encode Byte-mode bitstream: mode(4) + length(8) + payload + terminator + padding
    bits: list[int] = []

    def push_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push_bits(0b0100, 4)
    push_bits(len(raw), 8)
    for b in raw:
        push_bits(b, 8)

    terminator_len = min(4, spec.data_codewords * 8 - len(bits))
    bits.extend([0] * terminator_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = [
        int("".join(str(b) for b in bits[i : i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_cw) < spec.data_codewords:
        data_cw.append(pad_bytes[pad_idx])
        pad_idx ^= 1

    ec_cw = _reed_solomon_ec(data_cw, spec.ec_codewords)

    stream: list[int] = []
    for byte in data_cw + ec_cw:
        for shift in range(7, -1, -1):
            stream.append((byte >> shift) & 1)

    n = spec.size
    matrix = [[0] * n for _ in range(n)]
    reserved = [[False] * n for _ in range(n)]

    def place_finder(r0: int, c0: int) -> None:
        for dy in range(-1, 8):
            for dx in range(-1, 8):
                r, c = r0 + dy, c0 + dx
                if 0 <= r < n and 0 <= c < n:
                    reserved[r][c] = True
                    in_box = 0 <= dy <= 6 and 0 <= dx <= 6
                    is_dark = in_box and (
                        dy in (0, 6)
                        or dx in (0, 6)
                        or (2 <= dy <= 4 and 2 <= dx <= 4)
                    )
                    matrix[r][c] = 1 if is_dark else 0

    place_finder(0, 0)
    place_finder(0, n - 7)
    place_finder(n - 7, 0)

    if spec.align_pos > 0:
        a = spec.align_pos
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                reserved[a + dy][a + dx] = True
                matrix[a + dy][a + dx] = 1 if max(abs(dy), abs(dx)) != 1 else 0

    for i in range(8, n - 8):
        reserved[6][i] = True
        matrix[6][i] = 1 if i % 2 == 0 else 0
        reserved[i][6] = True
        matrix[i][6] = 1 if i % 2 == 0 else 0

    # Dark module & format info reservations
    reserved[n - 8][8] = True
    matrix[n - 8][8] = 1
    for i in range(9):
        reserved[8][i] = True
        reserved[i][8] = True
    for i in range(n - 8, n):
        reserved[8][i] = True
    for i in range(n - 7, n):
        reserved[i][8] = True

    # Place data bits in upward/downward 2-column zig-zag with Mask 0: (r + c) % 2 == 0
    bit_idx = 0
    upward = True
    col = n - 1
    while col > 0:
        if col == 6:
            col -= 1
        for step in range(n):
            r = (n - 1 - step) if upward else step
            for dc in (0, 1):
                c = col - dc
                if not reserved[r][c]:
                    bit = stream[bit_idx] if bit_idx < len(stream) else 0
                    bit_idx += 1
                    if (r + c) % 2 == 0:
                        bit ^= 1
                    matrix[r][c] = bit
        upward = not upward
        col -= 2

    # Format info for ECC Level L (01) + Mask 0 (000) -> 0x77C4
    fmt = 0x77C4
    r1 = (8, 8, 8, 8, 8, 8, 8, 8, 7, 5, 4, 3, 2, 1, 0)
    c1 = (0, 1, 2, 3, 4, 5, 7, 8, 8, 8, 8, 8, 8, 8, 8)
    for k in range(15):
        matrix[r1[k]][c1[k]] = (fmt >> (14 - k)) & 1
    for k in range(7):
        matrix[n - 1 - k][8] = (fmt >> (14 - k)) & 1
    for k in range(7, 15):
        matrix[8][n - 15 + k] = (fmt >> (14 - k)) & 1

    return matrix


def render_qr_image(
    text: str,
    width: int,
    height: int,
    quiet_zone: int = 4,
) -> Image.Image:
    """Render a QR code centered inside a white grayscale (L) image of (width, height)."""
    if width <= 0 or height <= 0:
        raise ValueError("Width and height must be positive integers.")

    matrix = generate_qr_matrix(text)
    n = len(matrix)
    total_modules = n + quiet_zone * 2
    module_px = max(1, min(width, height) // total_modules)
    qr_px = module_px * total_modules

    img = Image.new("L", (width, height), color=255)
    pixels = img.load()
    ox = (width - qr_px) // 2 + quiet_zone * module_px
    oy = (height - qr_px) // 2 + quiet_zone * module_px

    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val:
                y0 = oy + r * module_px
                x0 = ox + c * module_px
                for dy in range(module_px):
                    yy = y0 + dy
                    if 0 <= yy < height:
                        for dx in range(module_px):
                            xx = x0 + dx
                            if 0 <= xx < width:
                                pixels[xx, yy] = 0
    return img
