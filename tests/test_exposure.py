from base64 import b64decode

import numpy as np
import pytest

from inkproof.exposure import choose, exposure_set, tonal_band
from inkproof.positions import _solutions, position_set


def confusing():
    crop = np.full((14, 14), 240, np.uint8)
    crop[1:13, 10:12] = 20
    crop[9:12, 2] = 180
    crop[3, 3:10] = 160
    return crop


def test_impossible_photometry():
    # The free completion may keep the faint dot but discard the darker
    # band bridging the columns up to the digit. The band itself
    # lies above the point zone. No global cutoff permits both.
    crop = confusing()
    opt = dict(levels=[130, 211], budget=0)
    assert position_set(crop, 1, **opt)["compatible"] == [-1, 0]
    result = exposure_set(crop, 1, **opt)
    assert result["position"] == -1
    assert result["trials"][1]["free_distance"] == 0
    assert result["trials"][1]["distance"] == 1
    assert choose(result, budget=1)["position"] is None
    assert exposure_set(crop, 1, drift=10, **opt)["compatible"] == [-1]
    assert exposure_set(crop, 1, drift=11, **opt)["compatible"] == [-1, 0]


@pytest.mark.parametrize("style", ["raised", "baseline"])
@pytest.mark.parametrize("drift", [0, 2, 5])
def test_cover_proves_global_minima(style, drift):
    rng = np.random.default_rng(9)
    for digits in (1, 3, 5):
        a = rng.integers(94, 115, size=(10, 14), dtype=np.uint8)
        a[0:10, -1] = 20
        r = exposure_set(a, digits, levels=[98, 113], drift=drift, style=style)
        best = [None] * (digits + 1)
        low, high = r["thresholds"]
        head = low
        for left, right, lower in r["cover"]:
            assert head == left <= right
            head = right + 1
            relaxed = list(_solutions(a <= left - drift, a <= right + drift, r["zones"], digits))
            assert lower == [v for _, v, _ in relaxed]
            for i, val in enumerate(lower):
                if val is not None:
                    assert val >= r["trials"][i]["distance"]
            for q in range(left, right + 1):
                for pos, distance, _ in _solutions(
                    a <= q - drift, a <= q + drift, r["zones"], digits
                ):
                    if distance is not None and (best[pos + 1] is None or distance < best[pos + 1]):
                        best[pos + 1] = distance
        assert head == high + 1
        assert best == [t["distance"] for t in r["trials"]]
        for t in r["trials"]:
            q = t["threshold"]
            if q is not None:
                assert low <= q <= high
                bits = np.unpackbits(np.frombuffer(b64decode(t["mask"]), np.uint8))
                mask = bits[: a.size].reshape(a.shape).astype(bool)
                assert (
                    int((((a <= q - drift) & ~mask) | ((a > q + drift) & mask)).sum())
                    == t["distance"]
                )
        assert choose(r, [0, -1])["slots"] == [-1, 0]


def test_bad_data_and_budget():
    r = exposure_set(confusing(), 1, detail=False)
    assert "source" not in r and "cover" not in r
    assert tonal_band(confusing()) == [108, 165]
    with pytest.raises(ValueError):
        choose(r, budget=True)
    for x in ([1, 0], [0], [-1, 0, 0], [0, False]):
        with pytest.raises(ValueError):
            choose(r, x)
    for g in (13, -2, 0.4, False):
        with pytest.raises(ValueError):
            exposure_set(confusing(), 1, levels=[10, 35], drift=g)
    assert exposure_set(np.full((4, 4), 255, np.uint8), 2)["reason"] == "low_contrast"


def test_a_stroke_can_play_the_point_role():
    # Move the bridge to the point zone. Even one gray level of
    # independent drift can open a gap within that stroke.
    a = confusing()
    a[10, 3:10] = 160
    a[3, 3:10] = 240
    r = exposure_set(a, 1, drift=1, levels=[130, 211], budget=0)
    assert r["compatible"] == [-1, 0]
    assert r["trials"][1]["threshold"] < 179
    assert r["trials"][1]["spans"][0][0] >= 3
