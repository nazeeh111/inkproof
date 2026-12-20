"""Slow independent oracles for the sparse ordered-stroke certificate."""

from __future__ import annotations

from itertools import combinations, product

import numpy as np
import pytest

from inkproof.disclosure import minimum_pattern


def bad_images(height, width, zone, digits, slot):
    # Try every hypothetical completed binary image. Search all column
    # subsequences in the original bitmap without using prefix distances.
    outside = set(range(height)) - set(range(*zone))
    for img in range(1 << (height * width)):
        has = [any(img & (1 << (x * height + y)) for y in range(height)) for x in range(width)]
        tall = [any(img & (1 << (x * height + y)) for y in outside) for x in range(width)]
        for subseq in combinations(range(width), 2 * digits + 1):
            if any(has[x] for x in subseq[1::2]):
                continue
            if all(has[x] if i in (digits, slot) else tall[x] for i, x in enumerate(subseq[::2])):
                break
        else:
            yield img


def verify_all(h, w, zone, n, slot, budget, observations):
    """A bitset entry is the set of bad completions a disclosure rules out."""
    rivals = list(bad_images(h, w, zone, n, slot))
    all_bits = (1 << len(rivals)) - 1
    sites = []
    for pos in range(h * w):
        black = sum(1 << j for j, img in enumerate(rivals) if (img >> pos) & 1)
        sites.append([black, all_bits ^ black])
    for raw in observations:
        a = np.array(raw, dtype=np.uint8).reshape(w, h).T
        masks = [site[int(byte == 0)] for byte, site in zip(raw, sites, strict=True) if byte != 128]
        found = None
        # Try every subset size in order until no bad image can violate
        # <= K disclosed sites. Never assume a column is indivisible.
        at_least = [all_bits] + [0] * (budget + 1)
        for mask in masks:
            for i in range(budget + 1, 0, -1):
                at_least[i] |= at_least[i - 1] & mask
        if at_least[-1] == all_bits:
            for count in range(len(masks) + 1):
                for subset in combinations(masks, count):
                    at_least = [all_bits] + [0] * (budget + 1)
                    for mask in subset:
                        for i in range(budget + 1, 0, -1):
                            at_least[i] |= at_least[i - 1] & mask
                    if at_least[-1] == all_bits:
                        found = count
                        break
                if found is not None:
                    break
        result = minimum_pattern(a, n, slot, zone=zone, levels=[80, 176], budget=budget)
        assert result["observations"] == found, (raw, result, found)
        if found is not None:
            assert len(result["ink"]) + h * len(result["paper"]) == found
            assert result["status"] == "forced"
            assert all(a[y, x] == v == 0 for x, y, v in result["ink"])
            assert all(a[:, x].tolist() == v == [255] * h for x, v in result["paper"])
        else:
            assert result["status"] == "insufficient"
        yield found


@pytest.mark.parametrize(
    ("w", "n", "slot", "budget", "values"),
    [
        (3, 1, 0, 0, [0, 128, 255]),
        (4, 1, 0, 1, [0, 255]),
        (5, 2, 0, 0, [0, 255]),
        (5, 2, 1, 0, [0, 255]),
    ],
)
def test_all_sources_completions_and_smaller_disclosures(w, n, slot, budget, values):
    sizes = set(verify_all(2, w, (1, 2), n, slot, budget, product(values, repeat=2 * w)))
    assert None in sizes and len(sizes) > 1


@pytest.mark.parametrize(("width", "n", "slot", "k"), [(6, 1, 0, 2), (7, 2, 0, 1), (7, 2, 1, 1)])
def test_shared_and_repeated_strokes(width, n, slot, k):
    # Two-row, two-ink columns can be erased or merged with unequal costs.
    rows = [tuple(v for c in s for v in (c, c)) for s in product([0, 255], repeat=width)]
    best = set(verify_all(2, width, (1, 2), n, slot, k, rows))
    assert None in best and len(best) > 1


def group():
    gray = np.full((13, 27), 255, dtype=np.uint8)
    gray[2:12, 1:5] = 0
    gray[9:12, 9:11] = 0
    gray[2:12, 15:19] = 0
    gray[2:12, 22:26] = 0
    return gray


def test_independent_checker_and_abstention():
    from copy import deepcopy

    from inkproof.disclosure import disclose_point
    from tools.check_disclosure import check

    a = group()
    result = disclose_point(a, 3, levels=(80, 176), budget=2)
    assert result["status"] == "forced"
    assert result["position"] == 1
    proof = result["proof"]
    assert check(proof)["distance"] == 3
    assert not check(proof)["source_checked"]
    assert check(proof, a.tobytes(), minimum=True)["minimum_checked"]
    assert "source" not in proof
    assert proof["observations"] == 3 * (4 + 3 * 13)

    with pytest.raises(ValueError):
        check(proof, minimum=True)
    with pytest.raises(ValueError):
        check(proof, a[::-1].tobytes())
    for name, value in [
        ("digits", True),
        ("slot", False),
        ("slot", 0),
        ("budget", 3),
        ("observations", 13),
        ("pattern", "A"),
        ("zone", [0, 13]),
    ]:
        with pytest.raises(ValueError):
            check({**proof, name: value})
    for name, weight in [("paper", 13), ("ink", 1)]:
        tampered = deepcopy(proof)
        tampered[name].pop()
        tampered["observations"] -= weight
        with pytest.raises(ValueError):
            check(tampered)
        tampered[name].append(tampered[name][0])
        tampered["observations"] += weight
        with pytest.raises(ValueError):
            check(tampered)
    extra = deepcopy(proof)
    extra["observations"] += 1
    assert [4, 11, 0] not in extra["ink"]
    extra["ink"].append([4, 11, 0])
    assert check(extra, a.tobytes())["source_checked"]
    with pytest.raises(ValueError, match="minimum"):
        check(extra, a.tobytes(), minimum=True)
    a[9:12, 9:11] = 255
    assert disclose_point(a, 3, levels=(80, 176), budget=2)["reason"] == "no_mark"
    assert disclose_point(a, 3, levels=(80, 176), budget=3)["status"] == "abstain"


def test_split_disclosure_and_boundaries():
    from tools.check_disclosure import check

    # Three islands with single barriers. Requiring two occupied runs
    # after one violation needs only three ink sites, not two full copies.
    a = np.array([[0, 255, 0, 255, 0], [255] * 5], dtype=np.uint8)
    proof = minimum_pattern(a, 1, 0, levels=[0, 255], zone=[0, 1], budget=1)
    assert proof["observations"] == 7
    assert check(proof, a.tobytes(), minimum=True)["distance"] == 2
    for gray in [a.astype(float), np.ma.masked_array(a), a[:0]]:
        with pytest.raises(ValueError):
            minimum_pattern(gray, 1, 0, levels=[0, 255], zone=[0, 1])
    with pytest.raises(ValueError):
        minimum_pattern(a, 1, 1, levels=[0, 255], zone=[0, 1])
