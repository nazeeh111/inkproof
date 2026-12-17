"""Known-layout fixtures. No external OCR, ground-truth models or downloads."""

import json

import cv2
import numpy as np
import pytest

from inkproof.layout import inspect_layout


def page():
    return np.full((240, 440), 255, dtype=np.uint8)


def printed(gray, key, text, x, baseline, scale=1.0, *, color=0):
    mask = np.full_like(gray, 255)
    cv2.putText(
        mask,
        text,
        (x, baseline),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        color,
        1,
        lineType=cv2.LINE_AA,
    )
    np.minimum(gray, mask, out=gray)
    y, x = np.where(mask < 255)
    return {
        "id": key,
        "text": text,
        "box": [
            int(x.min()) - 2,
            int(y.min()) - 2,
            int(x.max()) + 3,
            int(y.max()) + 3,
        ],
    }


def test_exact_field_binding_is_separate_from_pixel_support():
    gray = page()  # Empty paper. Repeating a claim is still not visual evidence.
    entries = [
        {"id": "n", "text": "−0.40", "box": [22, 20, 76, 40]},
        {"id": "u", "text": "kPa", "box": [83, 20, 120, 40]},
        {"id": "z", "text": "", "box": [123, 20, 160, 40]},
    ]
    relations = [
        {"kind": "field", "ids": ["n", "u"], "value": "−0.40 kPa"},
        {"kind": "field", "ids": ["n", "u"], "value": "0.40 kPa"},
        {"kind": "field", "ids": ["n"], "value": ""},
        {"kind": "field", "ids": ["z"], "value": ""},
        {"kind": "order", "ids": ["n", "u"]},
    ]
    result = inspect_layout(gray, entries, relations)
    assert [r["status"] for r in result] == [
        "supported",
        "flag",
        "flag",
        "abstain",
        "abstain",
    ]
    assert result[0]["evidence"]["basis"] == "transcript"
    assert result[1]["evidence"]["transcription"] == "−0.40 kPa"
    assert result[0]["box"] == [22, 20, 120, 40]
    assert result[-1]["evidence"]["ink_boxes"] == [None, None]


def test_local_order_checks_ink_and_preserves_an_ambiguous_neighbor():
    g = page()
    entries = [
        printed(g, "a", "A", 15, 60),
        printed(g, "b", "B", 115, 60),
        printed(g, "c", "C", 115, 165),
        printed(g, "d", "D", 250, 185),
    ]
    relations = [
        {"kind": "order", "ids": ["a", "b"]},
        {"kind": "order", "ids": ["b", "a", "d"]},
        {"kind": "order", "ids": ["b", "c"], "axis": "y"},
        {"kind": "order", "ids": ["c", "b"], "axis": "y"},
        {"kind": "order", "ids": ["a", "c"]},
    ]
    rows = inspect_layout(g, entries, relations)
    assert [r["status"] for r in rows] == [
        "supported",
        "flag",
        "supported",
        "flag",
        "abstain",
    ]
    assert rows[1]["evidence"]["reversed_pairs"] == [0]
    assert rows[1]["evidence"]["unclear_pairs"] == [1]
    for entry in entries:
        entry["text"] = "the extractor changed its mind"
    assert inspect_layout(g, entries, relations) == rows


def test_swapped_table_rows_and_columns_even_if_the_strings_are_equal():
    g = page()
    entries = [
        printed(g, "r", "R7", 12, 80),
        printed(g, "col", "Q3", 155, 30),
        printed(g, "here", "146", 145, 80),
        printed(g, "below", "146", 145, 132),
        printed(g, "right", "146", 320, 80),
    ]
    relations = [{"kind": "cell", "ids": [key, "r", "col"]} for key in ["here", "below", "right"]]
    rows = inspect_layout(g, entries, relations)
    assert [r["status"] for r in rows] == ["supported", "flag", "flag"]
    assert rows[1]["evidence"]["row_offset_px"] >= 40
    assert rows[2]["evidence"]["column_offset_px"] >= 135
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows


@pytest.mark.parametrize(
    ("position", "offset", "scale"),
    [
        ("super", -16, 0.65),
        ("sub", 11, 0.65),
        ("baseline", 0, 1.0),
    ],
)
def test_script_uses_ink_height_not_box_height_or_character(position, offset, scale):
    g = page()
    entries = [
        printed(g, "base", "10", 10, 115),
        printed(g, "exp", "2", 52, 115 + offset, scale),
    ]
    # Identical top/bottom box coordinates hide the relative placement.
    for entry in entries:
        entry["box"][1::2] = [50, 142]
    requested = ["super", "sub", "baseline"]
    rows = inspect_layout(
        g,
        entries,
        [{"kind": "script", "ids": ["base", "exp"], "position": p} for p in requested],
    )
    assert [r["status"] for r in rows] == [
        "supported" if position == p else "flag" for p in requested
    ]
    assert rows[0]["evidence"]["observed"] == position
    assert rows[0]["evidence"]["basis"] == "ink_geometry"


def test_distant_or_faint_exponent_has_no_script_verdict():
    g = page()
    entries = [
        printed(g, "base", "10", 10, 105),
        printed(g, "distant", "2", 202, 90, 0.65),
        printed(g, "faint", "2", 52, 90, 0.65, color=241),
    ]
    rows = inspect_layout(
        g,
        entries,
        [
            {"kind": "script", "ids": ["base", key], "position": "super"}
            for key in ["distant", "faint"]
        ],
    )
    assert [r["status"] for r in rows] == ["abstain", "abstain"]


@pytest.mark.parametrize("end", [(328, 60), (328, 184), (64, 184)])
def test_blank_and_connected_diagrams(end):
    g = page()
    start = (64, 60)
    entries = []
    for key, (x, y) in zip(("a", "b"), (start, end), strict=True):
        cv2.circle(g, (x, y), 16, 0, 2)
        entries.append({"id": key, "text": key, "box": [x - 19, y - 19, x + 20, y + 20]})
    relation = {"kind": "link", "ids": ["a", "b"]}
    missing = inspect_layout(g, entries, [relation])[0]
    assert missing["status"] == "flag"
    cv2.line(g, start, end, 0, 1)
    connected = inspect_layout(g, entries, [relation])[0]
    assert connected["status"] == "supported"
    assert connected["evidence"]["ink_fraction"] == 1.0
    assert connected["evidence"]["basis"] == "pixels"


@pytest.mark.parametrize("segments", [[(90, 170)], [(84, 320), (84, 320)], [(1, 439)]])
def test_broken_cluttered_or_through_line_is_ambiguous(segments):
    g = page()
    entries = []
    for key, x in (("a", 64), ("b", 340)):
        cv2.circle(g, (x, 60), 16, 0, 2)
        entries.append({"id": key, "text": key, "box": [x - 19, 41, x + 20, 80]})
    for i, (left, right) in enumerate(segments):
        cv2.line(g, (left, 60 + i * 9), (right, 60 + i * 9), 0, 2)
    rows = inspect_layout(g, entries, [{"kind": "link", "ids": ["a", "b"]}])
    assert rows[0]["status"] == "abstain"


def test_opt_in_coverage_distinguishes_omission_blank_and_unclaimed():
    g = page()
    normal = printed(g, "number", "61.5", 15, 55)
    omitted = printed(g, "lost", "-4", 155, 55)
    omitted["text"] = ""
    missing = printed(g, "unseen", "0.008", 300, 110)
    ghost = {"id": "ghost", "text": "99.8", "box": [15, 90, 80, 120]}
    entries = [normal, omitted, ghost]
    # The integral grid predates the missing value.
    cv2.line(g, (0, 72), (439, 72), 20, 2)
    cv2.line(g, (120, 0), (120, 239), 20, 2)
    g[164:167, 256:258] = 0
    original = g.copy()
    assert inspect_layout(g, entries, []) == []
    rows = inspect_layout(g, entries, [], coverage=True)
    assert [(r["kind"], r["ids"], r["status"]) for r in rows] == [
        ("omission", ["lost"], "flag"),
        ("blank", ["ghost"], "flag"),
        ("unclaimed", [], "flag"),
    ]
    x, y, right, bottom = rows[-1]["box"]
    assert missing["box"][0] <= x < right <= missing["box"][2]
    assert missing["box"][1] <= y < bottom <= missing["box"][3]
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows
    np.testing.assert_array_equal(g, original)


def test_coverage_never_flags_tiny_faint_or_black_claims():
    g = page()
    weak = printed(g, "faint", "128", 12, 70, color=230)
    g[90:130, 90:160] = 0
    entries = [
        weak,
        {"id": "black", "text": "1", "box": [90, 90, 160, 130]},
        {"id": "tiny", "text": ".", "box": [4, 4, 5, 5]},
    ]
    rows = inspect_layout(g, entries, [], coverage=True)
    assert [r["status"] for r in rows] == ["abstain"] * 3


@pytest.mark.parametrize(
    "relation",
    [
        {"kind": "order", "ids": ["x"]},
        {"kind": "link", "ids": ["x", "x"]},
        {"kind": "cell", "ids": ["x", "y", "missing"]},
        {"kind": "order", "axis": "diag", "ids": ["x", "y"]},
        {"kind": "script", "ids": ["x", "y"]},
        {"kind": "field", "value": 12, "ids": ["x"]},
        {"kind": "unknown", "ids": ["x"]},
        {},
    ],
)
def test_malformed_claims_are_rejected(relation):
    entries = [
        {"id": "x", "text": "a", "box": [0, 0, 12, 12]},
        {"id": "y", "text": "b", "box": [14, 0, 26, 12]},
    ]
    with pytest.raises(ValueError):
        inspect_layout(page(), entries, [relation])


def test_invalid_input_is_not_a_visual_abstention():
    g = page()
    for image in (g.astype(float), g[..., None], g[:0]):
        with pytest.raises(ValueError):
            inspect_layout(image, [], [])
    word = {"id": "x", "text": "x", "box": [0, 0, 12, 12]}
    for box in ([1, 1, 1, 2], [-1, 1, 4, 2], [1, 1, 4, 241], [1.0, 1, 4, 6]):
        with pytest.raises(ValueError):
            inspect_layout(g, [dict(word, box=box)], [])
    with pytest.raises(ValueError):
        inspect_layout(g, [word, word], [])


def test_rule_crossing_empty_box_is_insufficient_evidence_for_omission():
    g = page()
    g[:, 80:83] = 0
    slot = {"id": "uncertain", "text": "", "box": [65, 75, 103, 98]}
    (row,) = inspect_layout(g, [slot], [], coverage=True)
    assert row["kind"] == "omission" and row["status"] == "abstain"


def test_dark_and_dense_pages_do_not_silently_pass_coverage():
    g = page()
    g.fill(0)
    (dark,) = inspect_layout(g, [], [], coverage=True)
    assert dark["status"] == "abstain"
    g[::2] = 255
    (dense,) = inspect_layout(g, [], [], coverage=True)
    assert dense["status"] == "abstain"


def test_pdf_raster_checks_a_flattened_negative_exponent_and_missing_column():
    from io import BytesIO

    import pypdfium2
    from reportlab.pdfgen.canvas import Canvas

    # Only pixels reach the check. The PDF text stream never supplies an answer.
    raw = BytesIO()
    canvas = Canvas(raw, pagesize=(240, 120), invariant=1)
    canvas.setFont("Times-Roman", 22)
    canvas.drawString(18, 44, "10")
    canvas.setFont("Times-Roman", 14)
    canvas.drawString(42, 54, "-3")
    canvas.setFont("Helvetica", 18)
    canvas.drawString(154, 44, "0.008")
    canvas.save()
    with pypdfium2.PdfDocument(raw.getvalue()) as pdf:
        bitmap = pdf[0].render(scale=2, grayscale=True)
        gray = bitmap.to_numpy().copy().reshape((240, 480))
    words = [
        {"id": "base", "text": "10", "box": [30, 80, 81, 162]},
        {"id": "power", "text": "-3", "box": [82, 80, 118, 162]},
    ]
    claims = [{"kind": "script", "ids": ["base", "power"], "position": "baseline"}]
    exponent, missing = inspect_layout(gray, words, claims, coverage=True)
    assert exponent["status"] == "flag"
    assert exponent["evidence"]["observed"] == "super"
    assert missing["kind"] == "unclaimed" and missing["box"][0] > 300


def sensitivity_sweep():
    """Optional development diagnostic. Run this file directly from the repository."""
    from collections import Counter
    from itertools import product
    from pathlib import Path
    from time import process_time

    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    assets = Path(__file__).resolve().parents[1] / "src" / "inkproof" / "assets"
    faces = sorted(assets.glob("*.ttf"))
    if not faces:
        raise FileNotFoundError("No test typefaces in source checkout")
    shifts = {"super": -0.38, "sub": 0.23, "baseline": 0}
    blur = [0, 0.6, 1.5]
    counts = {b: {"true": Counter(), "false": Counter()} for b in blur}
    claims = [{"kind": "script", "ids": ["a", "b"], "position": pos} for pos in shifts]
    cpu = 0
    for face, size in product(faces, [12, 18, 24, 36]):
        base = ImageFont.truetype(str(face), size)
        small = ImageFont.truetype(str(face), round(size * 0.68))
        x = 15 + round(base.getlength("10"))
        for value, actual, b in product(["2", "-3", "5"], shifts, blur):
            image = Image.new("L", (180, 144), 255)
            draw = ImageDraw.Draw(image)
            draw.text((10, 92), "10", 0, font=base, anchor="ls")
            font = base if actual == "baseline" else small
            draw.text((x, 92 + round(size * shifts[actual])), value, 0, font=font, anchor="ls")
            gray = np.asarray(image.filter(ImageFilter.GaussianBlur(b)) if b else image)
            words = [
                {"id": "a", "text": "10", "box": [4, 20, x - 2, 130]},
                {"id": "b", "text": value, "box": [x - 2, 20, 146, 130]},
            ]
            start = process_time()
            rows = inspect_layout(gray, words, claims)
            cpu += process_time() - start
            for position, row in zip(shifts, rows, strict=True):
                group = "true" if actual == position else "false"
                counts[b][group][row["status"]] += 1
    return {
        "fonts": [p.name for p in faces],
        "counts_by_blur": counts,
        "check_cpu_s": round(cpu, 4),
    }


if __name__ == "__main__":
    print(json.dumps(sensitivity_sweep(), indent=2))
