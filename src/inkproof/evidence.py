"""Source-bound questions with explicit geometric assumptions."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from .compact import optimize_first
from .contamination import border_envelope
from .exposure import tonal_band
from .frontier import ordered_pattern
from .positions import _contrast, _zones, position_set
from .runs import force_runs
from .source import load


def inspect_evidence(
    source,
    *,
    kind="leading",
    box=None,
    page=1,
    dpi=180,
    budget=1,
    levels=None,
    pale=False,
    style="baseline",
    body=None,
    digits=None,
    runs=None,
    rim=1,
):
    """Check an explicitly selected question, holding frame and cutoffs fixed.

    The outer record binds the question to its original pixels. The inner
    evidence can go directly to a standalone checker when available.
    """
    if kind not in ("leading", "runs", "pattern", "ownership"):
        raise ValueError("Choose leading, runs, pattern or ownership")
    if type(budget) is not int or not 0 <= budget <= 32768:
        raise ValueError("Use a nonnegative integer budget up to 32,768")
    if type(pale) is not bool or style not in ("raised", "baseline"):
        raise ValueError("Check pale and style")
    if levels is not None and (
        pale
        or not isinstance(levels, (tuple, list))
        or len(levels) != 2
        or not all(type(v) is int for v in levels)
        or not 0 <= levels[0] < levels[1] <= 255
    ):
        raise ValueError("Supply a distinct pair of ink and paper levels or use pale")
    if type(rim) is not int or not 0 <= rim <= 512 or (rim != 1 and kind != "ownership"):
        raise ValueError("Only ownership takes a rim width (0–512)")
    if kind in ("ownership", "pattern"):
        if type(digits) is not int or not 1 <= digits <= 20:
            raise ValueError("Supply 1–20 digits")
    elif digits is not None:
        raise ValueError("Only pattern and ownership take a digit count")
    if kind == "runs":
        if type(runs) is not int or not 1 <= runs <= 32768:
            raise ValueError("Supply an integer run count")
    elif runs is not None:
        raise ValueError("Only the runs test takes a run count")
    pages, digest, _ = load(source, pages=[page], dpi=dpi, embedded=False)
    im = pages[0]
    height, width = im.gray.shape
    if box is None:
        box = [0, 0, width, height]
    if not isinstance(box, (tuple, list)) or len(box) != 4 or not all(type(v) is int for v in box):
        raise ValueError("Supply four box coordinates")
    x, y, r, b = box
    if not (
        0 <= x < r <= width
        and 0 <= y < b <= height
        and r - x <= 512
        and b - y <= 160
        and (r - x) * (b - y) <= 32768
    ):
        raise ValueError("Select an in-page field up to 512 × 160 with at most 32,768 samples")
    crop = im.gray[y:b, x:r]
    if body is not None and (
        kind != "leading"
        or not isinstance(body, (tuple, list))
        or len(body) != 2
        or not all(type(v) is int for v in body)
        or not 0 <= body[0] < body[1] <= len(crop)
    ):
        raise ValueError("Supply an in-crop row band for leading")
    origin = dict(
        box=list(box),
        page=page,
        dpi=dpi,
        file_sha256=digest,
        page_sha256=im.digest,
        crop_sha256=sha256(crop.tobytes()).hexdigest(),
    )
    result = dict(
        schema="inkproof.evidence/1",
        kind=kind,
        origin=origin,
        status="abstain",
        budget=budget,
        evidence=None,
    )
    cut = levels or (tonal_band(crop) if pale else None) or _contrast(crop)
    if cut is None:
        return dict(result, reason="low_contrast")
    if kind == "leading":
        if body is None:
            frame = _zones(crop <= cut[0], style)
            if not frame:
                return dict(result, reason="short")
            body = frame["body"]
        proof = optimize_first(crop, body=body, levels=cut, budget=budget)["receipt"]
    elif kind == "runs":
        proof = force_runs(crop, runs, levels=cut, budget=budget)
    elif kind == "ownership":
        proof = border_envelope(crop, digits, levels=cut, budget=budget, style=style, rim=rim)
    else:
        fit = position_set(crop, digits, levels=cut, budget=budget, style=style, detail=False)
        result["fit"] = fit
        if fit["position"] is None:
            return dict(result, reason=fit["reason"])
        if fit["position"] < 0:
            return dict(result, reason="no_mark")
        proof = ordered_pattern(
            crop, digits, fit["position"], levels=cut, zone=fit["zones"]["point"], budget=budget
        )
    result["evidence"] = proof
    if proof["status"] in {"forced", "unique"}:
        result["status"] = proof["status"]
    else:
        result["reason"] = proof.get("reason", "insufficient")
    return result


def arguments(commands):
    geom = commands.add_parser(
        "evidence", help="Test a geometric condition and bind it to its source."
    )
    read = commands.add_parser(
        "read-separator", help="Compare separator positions with local PP-OCRv6."
    )
    edge = commands.add_parser(
        "aperture", help="Challenge a horizontal crop boundary using the surrounding page"
    )
    edge.add_argument("--models", type=Path, help="Also run five PP-OCRv6 controls")
    edge.add_argument("--claim", help="Read support for this exact claim using the optional reader")
    edge.add_argument(
        "--proof",
        choices=["left", "right"],
        help="Export a checkable disclosure for a challenged side",
    )
    for cmd in (geom, read, edge):
        cmd.add_argument("source", type=Path)
        cmd.add_argument(
            "--box",
            type=int,
            required=cmd is edge,
            nargs=4,
            metavar=("X", "Y", "R", "B"),
            help="Half-open crop on the upright page",
        )
        cmd.add_argument("--page", type=int, default=1)
        cmd.add_argument("--dpi", type=int, default=180)
        if cmd is not edge:
            cmd.add_argument("--digits", type=int, required=cmd is read)
        cmd.add_argument("-o", "--output", type=Path, help="JSON path (default stdout)")
    geom.add_argument(
        "--kind", choices=["leading", "runs", "pattern", "ownership"], default="leading"
    )
    geom.add_argument("--style", choices=["raised", "baseline"], default="baseline")
    geom.add_argument("--budget", type=int, default=1)
    geom.add_argument("--rim", type=int, default=1, help="Width of suspect border for ownership")
    geom.add_argument("--runs", type=int, help="Requested lower bound for runs")
    geom.add_argument(
        "--body", type=int, nargs=2, metavar=("TOP", "BOTTOM"), help="Crop-relative mandatory rows"
    )
    geom.add_argument(
        "--bare", action="store_true", help="Emit only the inner checker receipt when available"
    )
    b = geom.add_mutually_exclusive_group()
    b.add_argument("--levels", type=int, nargs=2, metavar=("INK", "PAPER"))
    b.add_argument("--pale", action="store_true")
    read.add_argument(
        "--models", required=True, type=Path, help="Verified local PP-OCRv6 small weights"
    )
    read.add_argument("--resize", choices=["native", "portable"], default="native")
    read.add_argument("--min-top-mass", type=float, default=0.0)
    read.add_argument("--min-grammar-mass", type=float, default=0.0)


def run(options):
    kw = vars(options).copy()
    command = kw.pop("command")
    kw.pop("output")
    if command == "aperture":
        from .aperture import aperture_test
        from .aperture_proof import disclose_aperture
        from .aperture_reader import ApertureReader, source_context

        models, side, claim = kw.pop("models"), kw.pop("proof"), kw.pop("claim")
        if models is not None:
            if side:
                raise ValueError("Use --proof without an OCR model")
            return ApertureReader(models).read(**kw, claim=claim)
        if claim is not None:
            raise ValueError("Pass --models to compare a literal claim")
        gray, inner, origin = source_context(**kw)
        if side:
            return disclose_aperture(gray, inner, side)
        return {"origin": origin, "geometry": aperture_test(gray, inner)}
    if command == "evidence":
        bare = kw.pop("bare")
        result = inspect_evidence(**kw)
        return result["evidence"] if bare and result["evidence"] is not None else result
    from .reader import SeparatorReader

    reader = SeparatorReader(
        kw.pop("models"),
        min_top_mass=kw.pop("min_top_mass"),
        min_grammar_mass=kw.pop("min_grammar_mass"),
        resize=kw.pop("resize"),
    )
    return reader.read(kw.pop("source"), kw.pop("digits"), **kw)
