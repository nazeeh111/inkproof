"""Replication-aware robustness against exact brute-force enumerations."""

import itertools
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof import refit
from inkproof.archive import BIRR, BIRR_TARGET, FOLDER, archive_demo
from inkproof.comparison import Pair, compare
from inkproof.samples import _counterexample, repetition, sample_bounds
from inkproof.window import _prepare
from tools.check_samples import check

EXAMPLE = Path(__file__).parents[1] / "examples" / "birr"


def test_real_repeated_grid():
    report = archive_demo(birr=True, validate=True)
    target = next(f for f in report.findings if f["ids"] == [BIRR_TARGET])
    assert len(report.findings) == 135
    assert "forecast" not in target["evidence"]
    path = FOLDER / (BIRR + ".png")
    gray = np.asarray(Image.open(path))
    assert repetition(gray) == (2, 2)
    cmp = target["evidence"]["comparison"]
    assert cmp["models"]["fit"] == "held-out gap"
    assert len(cmp["models"]["b"][0]["donors"]) == 16
    assert cmp["models"]["observed_box"] == [1366, 996, 1370, 1000]
    for key, n in {"grid": 1, "paper": 2, "pixel": 4}.items():
        proof = report["example"]["samples"][key]
        assert proof == json.loads((EXAMPLE / f"samples-{key}.json").read_bytes())
        assert proof["lower"] == proof["upper"] == n
        assert check(proof, cmp["witness"])["lower"] == n
    assert refit(report, path)["observations"] == 135
    altered = gray.copy()
    altered[0, 0] ^= 1
    assert repetition(altered) == (1, 1)
    # Equal colors in the selected crop alone are insufficient to assert global replication.
    with pytest.raises(ValueError):
        sample_bounds(cmp, page=altered, repeat=(2, 2))
    altered[996, 1367] ^= 1
    with pytest.raises(ValueError):
        sample_bounds(cmp, page=altered)


def test_square_bound_is_not_an_independence_claim():
    img = np.array([[12, 14], [14, 18]], np.uint8).repeat(3, axis=0).repeat(2, axis=1)
    assert repetition(img) == (2, 3)
    assert repetition(img[:, :-1]) == (1, 3)
    assert repetition(np.ones((8, 8), np.uint8)) == (1, 1)
    with pytest.raises(ValueError):
        repetition(img.astype(np.int32))


def test_face_stationarity():
    assert _counterexample([[2, -1], [-1, 2]]) is None
    assert _counterexample([[2, -1, -1], [-1, 2, -1], [-1, -1, 2]]) == [1, 1, 1]
    assert _counterexample([[9, -3], [-3, 1]]) == [1, 3]
    assert _counterexample([[9, -2], [-2, 1]]) is None
    assert _counterexample([[1, -1, 1], [-1, 1, -1], [1, -1, 1]]) in ([1, 1, 0], [0, 1, 1])


@pytest.mark.parametrize("limits", [(0, 255), (135, 220), (247, 247)])
def test_every_tied_replacement(limits):
    # Letter A is a constant paper plane, so the signed gap in favor of
    # B is concave over blended templates. Its minimum is at a vertex.
    rng = np.random.default_rng(1928)
    for _ in range(5):
        paper = 247
        b = rng.integers(32, 208, size=(4, 4), dtype=np.uint8)
        vals = rng.integers(20, 150, size=(2, 2), dtype=np.uint8)
        x = vals.repeat(2, 0).repeat(2, 1)
        a = np.full_like(x, paper)
        cmp = compare(x, (2, 6, 6, 10), Pair("", "B", a, b, {"paper": paper}), paper)
        assert cmp["preference"] == 1
        data, err = _prepare(cmp, 0)
        assert err is None
        cert = sample_bounds(cmp, repeat=[2, 2], limits=limits)
        check(cert)
        best = 5
        for changes in itertools.product((None, *set(limits)), repeat=4):
            n = sum(v is not None for v in changes)
            if n >= best:
                continue
            patch = vals.copy()
            for i, v in enumerate(changes):
                if v is not None:
                    patch.flat[i] = v
            z = patch.repeat(2, 0).repeat(2, 1).astype(int)
            if (((z - data.a) ** 2 - (z - data.b) ** 2).sum((1, 2)) <= 0).any():
                best = n
        assert cert["lower"] <= best
        if cert["upper"] is not None:
            assert best <= cert["upper"]
        if best <= 4:
            assert cert["upper"] == best
        else:
            assert cert["upper"] is None
        with pytest.raises(ValueError):
            sample_bounds(cmp, limits=(20, 10))
        with pytest.raises(ValueError):
            sample_bounds(cmp, repeat=(3, 4))
