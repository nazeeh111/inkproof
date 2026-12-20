"""Direct finite tests of every admissible digit and mark mask in tiny fields."""

from __future__ import annotations

import itertools
from base64 import b64decode
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof.positions import _fill, _solutions, locate_point, position_set

SRC = Path(__file__).parents[1] / "src/inkproof/demo"


def enumerate_costs(shape, zones, n):
    hh, ww = shape
    out = {j: [] for j in range(-1, n)}
    # Enumerate binary images first, without cuts or an interval recurrence.
    values = np.arange(1 << (hh * ww), dtype=np.uint32)
    pixels = ((values[:, None] >> np.arange(hh * ww)) & 1).reshape((-1, hh, ww)).astype(bool)
    for matrix in pixels:
        spans = []
        for occupied, group in itertools.groupby(enumerate(matrix.any(axis=0)), key=lambda a: a[1]):
            if occupied:
                cols = [c for c, _ in group]
                spans.append(matrix[:, cols])
        if len(spans) not in (n, n + 1):
            continue
        for j in [-1] if len(spans) == n else range(n):
            okay = True
            for i, patch in enumerate(spans):
                if i == j:
                    a, b = zones["point"]
                    okay &= (
                        patch.shape[1] <= zones["max_width"]
                        and patch.sum() >= 3
                        and patch[a:b].sum() == patch.sum()
                    )
                else:
                    a, b = zones["body"]
                    okay &= patch[a:b].any(axis=1).all()
            if okay:
                out[j].append(matrix)
    return out


@pytest.mark.parametrize("n,shape", [(1, (3, 4)), (2, (2, 6))])
def test_all_ternary_completions(n, shape):
    rng = np.random.default_rng(173)
    zones = {"point": [0, 2], "max_width": 2, "body": [1, shape[0]]}
    masks = enumerate_costs(shape, zones, n)
    for _ in range(18):
        label = rng.integers(0, 3, size=shape)
        dark, possible = label == 0, label != 2
        for j, cost, spans in _solutions(dark, possible, zones, n):
            exact = min(
                (int(np.count_nonzero((dark & ~a) | (~possible & a))) for a in masks[j]),
                default=None,
            )
            assert cost == exact
            if exact is not None:
                solution = _fill(possible, zones, spans, j)
                assert any(np.array_equal(solution, r) for r in masks[j])
                assert np.count_nonzero((dark & ~solution) | (~possible & solution)) == cost


def glyphs():
    page = np.full((19, 32), 255, np.uint8)
    for k in (8, 17, 26):
        page[2:17, k : k + 4] = 0
    page[14:17, 1:4] = 0
    return page


def test_more_than_one_raster_explains_a_reading():
    a = glyphs()
    result = position_set(a, 3, budget=1)
    assert result["position"] == 0
    cert = result["separation"]
    assert cert["observations"] == 122
    assert len(cert["anchors"]) == 4
    assert len(cert["barriers"]) == 3
    for hypothesis in result["trials"]:
        if hypothesis["distance"] is not None:
            mask = np.unpackbits(np.frombuffer(b64decode(hypothesis["mask"]), np.uint8))[
                : a.size
            ].reshape(a.shape)
            assert np.count_nonzero(mask != (a == 0)) == hypothesis["distance"]
    a[14:17, 1:4] = 201
    uncertain = position_set(a, 3, levels=[160, 240], budget=0)
    assert set(uncertain["compatible"]) == {-1, 0}
    assert uncertain["status"] == "abstain"
    a[:] = 255
    assert position_set(a, 3)["status"] == "abstain"


def test_ambiguity_and_refusal():
    a = glyphs()
    assert position_set(a, 3, budget=100)["reason"] == "ambiguous"
    assert position_set(a, 8, budget=0)["reason"] == "outside_model"
    for kw in (
        dict(style="middle"),
        dict(levels=[1, 1]),
        dict(budget=-1),
        dict(budget=True),
        dict(levels=["x", 3]),
    ):
        with pytest.raises(ValueError):
            position_set(a, 3, **kw)
    with pytest.raises(ValueError):
        position_set(a.astype(float), 3)
    with pytest.raises(ValueError):
        position_set(a, True)


def test_clipped_and_real_contrast():
    original = SRC / "relay.png"
    data = np.asarray(Image.open(original).convert("L"))
    full = locate_point(original, [730, 465, 806, 501], 3)
    assert full["compatible"] == [-1, 0]
    assert full["position"] is None
    assert position_set(data[593:629, 730:806], 3)["position"] == -1
    with pytest.raises(ValueError):
        locate_point(original, [0, 0, 2000, 1000], 3)
