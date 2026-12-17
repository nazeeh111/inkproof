"""Reconstruct shuffled reading sheets. No labels or system outputs are needed."""

from hashlib import sha256

from PIL import Image, ImageDraw

DIGITS = (
    "111101101101111",
    "010110010010111",
    "111001111100111",
    "111001111001111",
    "101101111001001",
    "111100111001111",
    "111100111101111",
    "111001010010010",
    "111101111101111",
    "111101111001111",
)
NCOL, NROW = 5, 10
WIDTH, HEIGHT = 390, 112
CAPACITY = NCOL * NROW


def key(field):
    identity = f"reading-v1|{field['page']}|{field['row']}|{field['column']}"
    return sha256(identity.encode("ascii")).digest()


def ordering(cells):
    return [
        dict(cell, sheet=i // CAPACITY + 1, slot=i % CAPACITY + 1)
        for i, cell in enumerate(sorted(cells, key=key))
    ]


def number(draw, x, y, value):
    """Render a fixed 3 by 5 pixel number with no font or system dependency."""
    for digit in f"{value:02d}":
        for i, bit in enumerate(DIGITS[int(digit)]):
            if bit == "1":
                a, b = x + 3 * (i % 3), y + 3 * (i // 3)
                draw.rectangle((a, b, a + 2, b + 2), fill=60)
        x += 12


def generate(pages, cells):
    order = ordering(cells)
    for base in range(0, len(cells), CAPACITY):
        sheet = Image.new("L", (WIDTH * NCOL, HEIGHT * NROW), 232)
        draw = ImageDraw.Draw(sheet)
        for cell in order[base : base + CAPACITY]:
            slot = cell["slot"]
            x = WIDTH * ((slot - 1) % NCOL)
            y = HEIGHT * ((slot - 1) // NCOL)
            number(draw, x + 7, y + 10, slot)
            crop = pages[cell["page"]].crop(cell["box"])
            scale = min(3, (WIDTH - 38) // crop.width, (HEIGHT - 6) // crop.height)
            if scale < 1:
                raise ValueError(f"Field too large for the sheet at slot {slot}")
            crop = crop.resize(
                (scale * crop.width, scale * crop.height), Image.Resampling.NEAREST
            )
            sheet.paste(
                crop,
                (
                    x + 32 + (WIDTH - 32 - crop.width) // 2,
                    y + (HEIGHT - crop.height) // 2,
                ),
            )
        yield base // CAPACITY + 1, sheet
