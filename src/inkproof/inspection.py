"""Additional local checks with explicit assumptions and portable receipts."""

from __future__ import annotations

from pathlib import Path

from .exposure import exposure_set, tonal_band
from .positions import position_set
from .relative import script_position
from .source import load


def inspect_point(
    source,
    box,
    digits,
    *,
    page=1,
    dpi=180,
    style="baseline",
    budget=1,
    levels=None,
    pale=False,
    drift=None,
):
    """Inspect one crop without reading the submitted digits.

    The count and style are assumptions. Passing drift selects a shared
    cutoff and bounded offsets instead of independent pixel ambiguity.
    """
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(type(i) is int for i in box):
        raise ValueError("Supply a half-open pixel box")
    if type(pale) is not bool or (pale and levels is not None):
        raise ValueError("Choose either pale stock or explicit cutoffs")
    images, digest, _ = load(source, dpi=dpi, pages=[page])
    im = images[0]
    x, y, r, b = box
    if not (0 <= x < r <= im.gray.shape[1] and 0 <= y < b <= im.gray.shape[0]):
        raise ValueError("Crop is outside the selected page")
    crop = im.gray[y:b, x:r]
    if pale:
        levels = tonal_band(crop)
    common = dict(style=style, budget=budget, levels=levels)
    if drift is None:
        record = position_set(crop, digits, **common)
    else:
        record = exposure_set(crop, digits, drift=drift, **common)
    record["origin"] = dict(
        box=list(box), page=page, dpi=dpi, file_sha256=digest, page_sha256=im.digest
    )
    return record


def inspect_script(source, base, operand, *, page=1, dpi=180, levels=(80, 176), budget=2):
    """Check local vertical placement, independent of symbol identity."""
    images, digest, _ = load(source, dpi=dpi, pages=[page])
    im = images[0]
    record = script_position(im.gray, base, operand, levels=levels, budget=budget)
    record["origin"] = dict(page=page, dpi=dpi, file_sha256=digest, page_sha256=im.digest)
    return record


def arguments(commands):
    point = commands.add_parser(
        "positions", help="Locate a decimal point given only a digit count."
    )
    script = commands.add_parser(
        "script", help="Check superscript, subscript or baseline placement."
    )
    box = dict(type=int, nargs=4, required=True, metavar=("X", "Y", "R", "B"))
    for cmd in (point, script):
        cmd.add_argument("source", type=Path)
        cmd.add_argument("--dpi", type=int, default=180)
        cmd.add_argument("--page", type=int, default=1)
        cmd.add_argument(
            "-o", "--output", type=Path, help="Write a .json receipt. Default is stdout."
        )
    point.add_argument("--box", **box)
    point.add_argument(
        "--digits", type=int, required=True, help="Assumed number of printed digits."
    )
    point.add_argument("--style", choices=["baseline", "raised"], default="baseline")
    point.add_argument("--budget", type=int, default=1, help="Maximum certain-pixel disagreements.")
    band = point.add_mutually_exclusive_group()
    band.add_argument(
        "--pale", action="store_true", help="Use the band studied on pale old-style print."
    )
    band.add_argument("--levels", type=int, nargs=2, metavar=("INK", "PAPER"))
    point.add_argument("--drift", type=int, help="Share one cutoff with this much local variation.")
    script.add_argument("--base", **box)
    script.add_argument("--operand", **box)
    script.add_argument("--budget", type=int, default=2)
    script.add_argument("--levels", type=int, nargs=2, metavar=("LOW", "HIGH"), default=(80, 176))


def run(options):
    payload = vars(options).copy()
    method = inspect_script if payload.pop("command") == "script" else inspect_point
    payload.pop("output")
    return method(**payload)
