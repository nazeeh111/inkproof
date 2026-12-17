from copy import deepcopy

import numpy as np
import pytest
from PIL import Image, ImageDraw

from inkproof import duel, verify
from inkproof.atlas import Field, _donor_weight, fit
from inkproof.raster import font
from inkproof.segments import segment
from inkproof.witness import replay


def sample(value="81.25", w=148):
    im = Image.new("L", (w, 60), 255)
    ImageDraw.Draw(im).text((5, 3), value, font=font("Tinos", 46), fill=13)
    return np.asarray(im)


def test_closed_pair_never_silently_substitutes_a_third_reading():
    gray = sample()
    box = [0, 0, 148, 60]
    a, b = "31.25", "61.25"
    ab = duel(gray, box, a, b)
    ba = duel(gray, box, b, a)
    assert ab["labels"] == [a, b] and ab["witness"]["labels"] == [a, b]
    assert ba["labels"] == [b, a]
    assert ab["probes"] == {k: -v for k, v in ba["probes"].items()}
    assert ab["flip_pixels"] == ba["flip_pixels"]
    assert replay(ab["witness"], gray)["gap"] == -replay(ba["witness"], gray)["gap"]
    for x, y in [("81.25", "81.25"), ("-81.25", "−81.25")]:
        tie = duel(gray, box, x, y)
        assert tie["status"] == "abstain" and tie["preference"] == 0


def test_repeated_photocopies_cannot_create_votes():
    def build(xs):
        fields = [Field(1, "target", (0, 0, 60, 60), segment(sample("3", 60)))]
        for j, x in enumerate(xs):
            fields.append(Field(1, str(j), (x, 0, x + 60, 60), segment(sample("8", 60))))
        fit(fields)
        return fields[0].readings[0]

    baseline = build([80])
    for positions in ([80, 80, 80], [80, 160, 240, 320, 400, 480, 560, 640]):
        duplicated = build(positions)
        assert duplicated.references == {}
        np.testing.assert_allclose(duplicated.costs, baseline.costs, atol=1e-6)


def test_physical_folds_ignore_blank_margins_and_ocr_labels():
    patch = sample()
    gray = np.concatenate([patch] * 3, axis=1)
    words = [
        {"id": str(i), "text": "81.25", "box": [148 * i + dx, 0, 148 * (i + 1), 60]}
        for i, dx in enumerate([0, 1, 2])
    ]
    original = verify(gray, words, check_edges=False)
    assert len({f["evidence"]["comparison"]["models"]["fold"] for f in original.findings}) == 1
    changed = deepcopy(words)
    changed[0]["text"] = "8I.25"
    after = verify(gray, changed, check_edges=False)
    assert next(f for f in original.findings if f["ids"] == ["1"]) == next(
        f for f in after.findings if f["ids"] == ["1"]
    )


def test_mixing_cost_monotone_at_former_discontinuity():
    base = 0.05

    def cost(d):
        return base + _donor_weight(d) * d

    x = np.linspace(-0.05, 1, 500)
    assert np.all(np.diff([cost(d) for d in x]) > 0)
    assert 0 < cost(0.060001) - cost(0.059999) < 0.000002


def test_bad_display_cannot_be_replayed():
    gray = sample()
    r = verify(gray, [{"box": [0, 0, 148, 60], "text": "31.25"}])
    assert r.replay(gray)["witnesses"] == 1
    for key in ["rasters", "scale", "flip_side", "nominal", "stable"]:
        altered = deepcopy(r)
        ev = altered.findings[0]["evidence"]
        c = ev["comparison"]
        if key == "rasters":
            ev["rasters"].reverse()
        elif key == "nominal":
            c["probes"][key] += 1
        elif key == "stable":
            c[key] = not c[key]
        else:
            c[key] += 1
        with pytest.raises(ValueError, match="disagree"):
            altered.replay(gray)


def test_uniform_flip_minimum_against_six_separate_probes():
    import base64

    import cv2

    from inkproof.comparison import _shift
    from inkproof.witness import measure

    gray = sample()
    result = duel(gray, [0, 0, 148, 60], "81.25", "31.25")
    x, y, r, b = result["box"]
    patch, a, z = [
        np.frombuffer(base64.b64decode(s), dtype=np.uint8).reshape(b - y, r - x)
        for s in result["witness"]["planes"]
    ]
    counts = []
    for dx, dy in [(0, 0), (0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5), (None, None)]:
        if dx is None:
            left, right = (cv2.GaussianBlur(m, (3, 3), 0.65) for m in (a, z))
        else:
            left, right = (_shift(m, dx, dy, 255) for m in (a, z))
        stats = measure(patch, left, right)
        counts.append(stats["flip_pixels"] if stats["gap"] * result["preference"] > 0 else 0)
    assert min(counts) == result["envelope"]["uniform_flip_pixels"]
    assert sorted(counts) == sorted(result["envelope"]["by_probe"].values())
