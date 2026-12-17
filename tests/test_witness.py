from itertools import combinations, product

import numpy as np
import pytest

from inkproof.witness import contributions, make_witness, measure, replay


def test_exact_against_exhaustive_subsets_and_pixels():
    rng = np.random.default_rng(27)
    for _ in range(15):
        x, a, b = rng.integers(0, 256, (3, 2, 3), dtype=np.uint8)
        result = measure(x, a, b)
        assert result["gap"] == contributions(x, a, b).sum()
        assert measure(x, b, a)["flip_pixels"] == result["flip_pixels"]
        sign = np.sign(result["gap"])
        if not sign:
            continue
        sets = []
        for count in range(1, 7):
            for indices in combinations(range(6), count):
                for edits in product((0, 255), repeat=count):
                    altered = x.copy()
                    altered.ravel()[list(indices)] = edits
                    if sign * contributions(altered, a, b).sum() <= 0:
                        sets.append(set(indices))
                        break
        assert min(map(len, sets)) == result["flip_pixels"]
        assert (
            min(
                count
                for count in range(7)
                if any(all(set(pin) & s for s in sets) for pin in combinations(range(6), count))
            )
            == result["pin_pixels"]
        )
        assert (
            min(
                1
                + max(
                    max(i // 3 for i in s) - min(i // 3 for i in s),
                    max(i % 3 for i in s) - min(i % 3 for i in s),
                )
                for s in sets
            )
            == result["flip_patch"]["side"]
        )


def test_roundtrip_and_source_replay():
    source = np.array([[0, 255], [255, 0]], dtype=np.uint8)
    w = make_witness(source, source, 255 - source, box=[1, 0, 3, 2], labels=["A", "B"])
    page = np.pad(source, ((0, 2), (1, 0)), constant_values=255)
    assert replay(w, page)["gap"] == -4 * 255**2
    assert replay(w)["flip_pixels"] == 2
    assert replay(w)["pin_pixels"] == 3
    with pytest.raises(ValueError, match="source differs"):
        replay(w, 255 - page)
    w["metrics"]["gap"] += 1
    with pytest.raises(ValueError, match="metrics"):
        replay(w, page)


def test_ties_and_rejections():
    x = np.array([[1, 2]], dtype=np.uint8)
    assert measure(x, x, x)["flip_patch"] is None
    assert measure(x, x, x)["flip_pixels"] == 0
    with pytest.raises(ValueError):
        measure(x, x, x.T)
    with pytest.raises(ValueError):
        measure(x, x, 1.0 * x)
    with pytest.raises(ValueError):
        replay({})
