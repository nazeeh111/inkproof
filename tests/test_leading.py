"""Small exact pixel oracle for all first-run alternatives and disclosures."""

from __future__ import annotations

import itertools
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from inkproof.leading import first_run
from tools.check_leading import check


def oracle(h, w, body):
    """Enumerate all bitmaps. State digits are unknown, dark, paper."""
    n = w * h
    rivals = []
    for flat in itertools.product((1, 2), repeat=n):
        cols = [[idx for idx in range(h) if flat[idx * w + x] == 1] for x in range(w)]
        start = next((i for i, c in enumerate(cols) if c), None)
        if start is None:
            rivals.append(flat)
            continue
        actual = set()
        for col in cols[start:]:
            if not col:
                break
            actual.update(col)
        if set(range(*body)) <= actual:
            rivals.append(flat)
    # Distance to a literal adverse completion, even on partial disclosures.
    labels = np.asarray(list(itertools.product((0, 1, 2), repeat=n)), dtype=np.int8)
    ref = np.asarray(rivals, dtype=np.int8)
    # Hamming disagreement computed with two indicator products.
    scores = []
    for a in np.array_split(labels, max(1, len(labels) // 256)):
        cost = (a == 1).astype("i1") @ (ref == 2).T + (a == 2).astype("i1") @ (ref == 1).T
        scores.append(cost.min(1))
    scores = np.concatenate(scores)
    available = (labels != 0).sum(1)
    for k in range(body[1] - body[0]):
        optimum = np.where(scores > k, available, n + 1).reshape([3] * n)
        # Each sample may independently be hidden. Minimize across every
        # possible submask, without assumptions about rows or columns.
        for i in range(n):
            vectors = np.moveaxis(optimum, i, 0)
            vectors[1:] = np.minimum(vectors[1:], vectors[0:1])
        yield k, labels, scores, optimum.ravel()


def audit(h, w, body, *, step=1):
    count = optimal = forced = 0
    palette = np.array([130, 50, 245], dtype="u1")
    for k, labels, distance, best in oracle(h, w, body):
        for i in range(0, len(labels), step):
            a = palette[labels[i]].reshape(h, w)
            r = first_run(a, body=body, budget=k)
            assert r["distance"] == distance[i]
            assert (r["status"] == "forced") == bool(distance[i] > k)
            check(r, a.tobytes())
            count += 1
            if distance[i] <= k:
                assert best[i] == w * h + 1
                continue
            forced += 1
            assert r["lower_bound"] <= best[i] <= r["observations"]
            if r["minimum_proved"]:
                optimal += 1
                assert r["observations"] == best[i]
    return count, forced, optimal


@pytest.mark.parametrize(("h", "w", "body", "step"), [(2, 3, (1, 2), 1), (3, 3, (1, 3), 19)])
def test_compares_every_bitmap_and_disclosure(h, w, body, step):
    total, forced, exact = audit(h, w, body, step=step)
    assert total > forced >= exact > 0


def test_birr_evidence_and_adversaries():
    raw = (Path(__file__).resolve().parents[1] / "examples/434/crop.gray").read_bytes()
    a = np.frombuffer(raw, dtype="u1").reshape(32, 56)
    for k in range(5):
        r = first_run(a, body=[11, 23], levels=[153, 179], budget=k)
        assert r["distance"] == 4
        if k == 4:
            assert not check(r, raw)["forced"]
            break
        assert check(r, raw)["minimum_checked"]
        assert not check(r)["minimum_checked"]
        assert r["observations"] == 42 * (k + 1)
        for field, value in (
            ("budget", 4),
            ("size", [56, True]),
            ("distance", 3),
            ("observations", 1),
            ("body", [3, 9]),
            ("interval", None),
            ("lower_bound", 0),
        ):
            with pytest.raises(ValueError):
                check({**r, field: value}, raw)
        for part in ("samples", "edits"):
            bad = deepcopy(r)
            bad[part][0] = bad[part][1]
            with pytest.raises(ValueError):
                check(bad, raw)
        with pytest.raises(ValueError):
            check(r, raw[::-1])


def test_unusual_extents_and_counters():
    rng = np.random.default_rng(3276)
    for h, w in [(1, 1), (3, 1), (5, 11), (15, 27), (8, 61)]:
        for _ in range(12):
            a = rng.choice(np.array([0, 131, 255], dtype="u1"), (h, w), p=[0.13, 0.09, 0.78])
            y = int(rng.integers(h))
            for k in (0, 1, 3):
                r = first_run(a, body=(y, h), budget=k)
                check(r, a.tobytes())
    a = np.zeros((3, 4), dtype="u1")
    for p in (dict(body=(1, 4)), dict(body=(0, 1), budget=True), dict(body=(1, 2), levels=(2, 1))):
        with pytest.raises(ValueError):
            first_run(a, **p)


if __name__ == "__main__":
    for body in [(1, 3), (0, 3), (1, 2)]:
        print("3 × 3", body, audit(3, 3, body), flush=True)
