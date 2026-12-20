"""Brute-force revelation oracle and independent bound checks."""

import unittest
from copy import deepcopy
from itertools import combinations, product
from random import Random

from inkproof.aperture import _edge, _policy
from inkproof.aperture_proof import _paper, _select, disclose_aperture
from tools.check_aperture import _costs, _lower, _paper_dual, check


def masks(height, radius):
    # Enumerate states with fewer known cells first.
    for flat in product((2, 0, 1), repeat=2 * height * radius):
        yield tuple(bytes(flat[i : i + 2 * radius]) for i in range(0, len(flat), 2 * radius))


def deletion(rows):
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v != 2:
                new = row[:x] + b"\2" + row[x + 1 :]
                yield rows[:y] + (new,) + rows[y + 1 :]


def literal_oracle(h, r, g, s, t, b, a, d):
    p = dict(radius=r, gap_width=g, stripe_width=s, stripe_rows=t, body_rows=b, shared_rows=a)
    optimum = {}
    feasible = 0
    proved = 0
    for rows in masks(h, r):
        if min(_costs(rows, p).values()) < d:
            continue
        # Every proper subset can be reached by hiding one more known site.
        # A failed intermediate cannot become valid by further hiding.
        size = sum(sum(v != 2 for v in row) for row in rows)
        opt = optimum[rows] = min([size] + [optimum[m] for m in deletion(rows) if m in optimum])
        sites, lower, replay = _select(rows, p, d)
        assert lower == _lower(rows, p, d)
        assert min(replay.values()) >= d
        assert sum(lower.values()) <= opt <= len(sites)
        if sum(lower.values()) == len(sites):
            assert opt == len(sites)
            proved += 1
        feasible += 1
    return feasible, proved


class TestDisclosure(unittest.TestCase):
    def test_all_subsets(self):
        for case in [
            (3, 1, 1, 1, 3, 2, 1, 1),
            (2, 2, 2, 1, 2, 2, 1, 1),
            (2, 2, 1, 2, 2, 1, 1, 1),
            (4, 1, 1, 1, 4, 2, 1, 2),
        ]:
            n, certified = literal_oracle(*case)
            self.assertGreater(n, 0)
            self.assertEqual(certified, n)

    def test_paper_duality(self):
        rng = Random(94509)
        for _ in range(120):
            h, w = rng.randrange(1, 17), rng.randrange(2, 25)
            s = rng.randrange(1, w + 1)
            # Require different paper rows as the stripe window advances.
            rows = [bytes(w)]
            rows.extend(bytes(rng.random() < 0.13 for _ in range(w)) for _ in range(h - 1))
            d = min(sum(not any(row[i : i + s]) for row in rows) for i in range(w - s + 1))
            paper = [sum((row[x] == 0) << y for y, row in enumerate(rows)) for x in range(w)]
            self.assertEqual(len(_paper(rows, s, d)), _paper_dual(paper, s, d))

    def test_many_orders(self):
        rng = Random(773784)
        n = 0
        for _ in range(60):
            h = rng.randrange(12, 45)
            p = _policy(h)
            r = h // 2
            rows = [
                bytes(
                    0 if y < h // 6 or y >= h - h // 6 else rng.choice((1, 1, 1, 0, 0, 0, 2))
                    for _ in range(2 * r)
                )
                for y in range(h)
            ]
            dist = _edge(rows, r, p)["distance"]
            for d in sorted({1, dist // 2, dist}):
                if 1 <= d <= dist:
                    sites, bounds, proof = _select(rows, p, d)
                    self.assertEqual(_lower(rows, p, d), bounds)
                    self.assertGreaterEqual(min(proof.values()), d)
                    self.assertLessEqual(sum(bounds.values()), len(sites))
                    n += 1
        self.assertGreater(n, 50)

    def test_collision_bound_and_remaining_gap(self):
        examples = (
            (
                "10001111",
                "10110011",
                "00000100",
                "01000100",
                "00000100",
                "10000100",
                "10001010",
                "00111001",
            ),
            (
                "01010010",
                "00010000",
                "00001100",
                "10001000",
                "00000100",
                "00110011",
                "10000000",
                "00110010",
            ),
        )
        for i, bitmap in enumerate(examples):
            pixels = bytes(0 if v == "1" else 255 for row in bitmap for v in row)
            record = disclose_aperture(
                pixels, [4, 0, 8, 8], "left", width=8, levels=[0, 255], allowance=2
            )
            self.assertEqual(len(record["samples"]), 34)
            self.assertEqual(sum(record["lower"].values()), 34 - i)
            self.assertEqual(check(record, pixels)["minimum_proved"], i == 0)
        # For the second fixture the lower bound of 33 cannot be attained.
        # All 9-site ink subsets fail one of the gap or row requirements.
        sites = [(y, x) for y, row in enumerate(examples[1]) for x, v in enumerate(row) if v == "1"]
        self.assertEqual(len(sites), 17)
        for selected in combinations(sites, 9):
            if any(sum(start <= x < start + 2 for _, x in selected) < 3 for start in (2, 3, 4)):
                continue
            left, right = [0] * 8, [0] * 8
            for y, x in selected:
                (left if x < 4 else right)[y] += 1
            totals = sorted(a + b for a, b in zip(left, right, strict=True))
            paired = sorted(min(a, b) for a, b in zip(left, right, strict=True))
            self.assertLess(min(sum(totals[:5]), sum(paired[:7])), 3)

    def test_source_and_tampering(self):
        data = bytes(
            0 if 6 <= x < 14 and 3 <= y < 17 else 255 for y in range(20) for x in range(60)
        )
        box = [10, 0, 50, 20]
        out = disclose_aperture(data, box, "left", width=60)
        self.assertTrue(check(out, data)["sufficient"])
        self.assertIsNone(check(out)["minimum_proved"])
        with self.assertRaises(ValueError):
            disclose_aperture(data, box, "right", width=60)
        with self.assertRaises(ValueError):
            check(out, bytes(len(data)))
        for key, value in [
            ("side", "right"),
            ("minimum_proved", 1),
            ("allowance", 20),
            ("sha256", "!"),
            ("size", [60, False]),
            ("lower", {"paper": 1, "ink": 0}),
            ("samples", out["samples"] + [out["samples"][0]]),
            ("samples", out["samples"][:-1]),
        ]:
            forged = deepcopy(out)
            forged[key] = value
            with self.assertRaises(ValueError):
                check(forged, data)


if __name__ == "__main__":
    unittest.main()
