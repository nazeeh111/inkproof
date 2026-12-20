"""Literal bitmap checks for the boundary detector and its witnesses."""

import unittest
from itertools import product

from inkproof.aperture import _edge, aperture_test


def alternatives(mask, h, p):
    """Enumerate each admissible strip directly on one binary bitmap."""
    r, g, s = p["radius"], p["gap_width"], p["stripe_width"]
    halves = (2**r - 1, (2**r - 1) << r)
    rows = [mask >> (y * 2 * r) & (4**r - 1) for y in range(h)]
    return {
        "gap": any(all((row >> x & (2**g - 1)) == 0 for row in rows) for x in range(r - g, r + 1)),
        "rule": any(
            sum(bool(row >> x & (2**s - 1)) for row in rows) >= p["stripe_rows"]
            for x in range(2 * r - s + 1)
        ),
        "sparse": sum(bool(row) for row in rows) < p["body_rows"],
        "unaligned": sum(all(row & half for half in halves) for row in rows) < p["shared_rows"],
    }


def witness(rows, result, policy):
    """Replay the disclosed edits independently."""
    start, _, end, height = result["band"]
    flips = {tuple(xy) for xy in result["flips"]}
    if len(flips) != result["distance"]:
        return False
    for x, y in flips:
        if not (start <= x < end and 0 <= y < height):
            return False
        if rows[y][x - start] == 2:
            return False
    bits = []
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            before = result["free_as_ink"] if v == 2 else bool(v)
            bits.append(before ^ ((x + start, y) in flips))
    mask = sum(bit << i for i, bit in enumerate(bits))
    return alternatives(mask, height, policy)[result["closest"]]


def specimen():
    """A solid patch crossing only the left edge. The outer background is white."""
    return bytearray(
        0 if 6 <= x < 14 and 3 <= y < 17 else 255 for y in range(20) for x in range(60)
    )


class TestAperture(unittest.TestCase):
    def test_all_ternary(self):
        for height, radius, gap, stripe, wall, body, shared in (
            (3, 1, 1, 1, 3, 2, 1),
            (2, 2, 2, 1, 2, 2, 1),
            (2, 2, 1, 2, 2, 2, 2),
        ):
            p = dict(
                radius=radius,
                gap_width=gap,
                stripe_width=stripe,
                stripe_rows=wall,
                body_rows=body,
                shared_rows=shared,
            )
            n = 2 * radius * height
            lookup = [alternatives(m, height, p) for m in range(1 << n)]
            rivals = {key: [m for m, a in enumerate(lookup) if a[key]] for key in lookup[0]}
            for state in product(range(3), repeat=n):
                dark = sum((v == 1) << i for i, v in enumerate(state))
                fixed = sum((v != 2) << i for i, v in enumerate(state))
                truth = {
                    key: min(((m ^ dark) & fixed).bit_count() for m in masks)
                    for key, masks in rivals.items()
                }
                rows = [bytes(state[k : k + 2 * radius]) for k in range(0, n, 2 * radius)]
                result = _edge(rows, radius + 7, p)
                self.assertEqual(result["costs"], truth)
                self.assertEqual(result["distance"], min(truth.values()))
                self.assertTrue(witness(rows, result, p))

    def test_boundary_and_counterexample(self):
        data = specimen()
        box = [10, 0, 50, 20]
        r = aperture_test(data, box, width=60)
        left = r["edges"]["left"]
        self.assertEqual(r["status"], "inspect")
        self.assertEqual(left["distance"], 4)
        self.assertEqual(left["closest"], "rule")
        self.assertEqual(r["edges"]["right"]["distance"], 0)
        for x, y in left["flips"]:
            data[x + y * 60] = 0
        altered = aperture_test(data, box, width=60, levels=r["levels"])
        self.assertEqual(altered["status"], "no_signal")
        self.assertEqual(altered["distance"], 0)

    def test_alignment_mirror_and_faint(self):
        data = specimen()
        box = [10, 0, 50, 20]
        opts = {"width": 60, "levels": [50, 200]}
        original = aperture_test(data, box, **opts)
        mirror = aperture_test(data[::-1], box, **opts)
        self.assertEqual(original["edges"]["left"]["costs"], mirror["edges"]["right"]["costs"])
        self.assertEqual(aperture_test(data, box, allowance=4, **opts)["status"], "no_signal")
        for y in (0, 1, 2, 17):
            data[8 + y * 60] = 128
        self.assertEqual(aperture_test(data, box, **opts)["distance"], 0)

    def test_abstain_and_contract(self):
        box = [10, 0, 50, 20]
        data = specimen()
        self.assertEqual(aperture_test(bytes(len(data)), box, width=60)["reason"], "low_contrast")
        blind = aperture_test(data, [0, 0, 50, 20], width=60)
        self.assertEqual(blind["status"], "insufficient")
        self.assertIsNone(blind["edges"]["left"])
        self.assertEqual(aperture_test(data, [10, 0, 60, 20], width=60)["status"], "inspect")
        self.assertEqual(
            aperture_test(memoryview(data).cast("B", (20, 60)), box),
            aperture_test(data, box, width=60),
        )
        with self.assertRaises(ValueError):
            aperture_test(data, box, width=59)
        for bad in ([10, 1, 50, 20], [10, 0, 50, 19], [10, 0, 61, 20], [True, 0, 50, 20]):
            with self.assertRaises(ValueError):
                aperture_test(data, bad, width=60)
        for opts in ({"levels": [128, 128]}, {"allowance": False}, {"levels": [1.0, 2]}):
            with self.assertRaises(ValueError):
                aperture_test(data, box, width=60, **opts)


if __name__ == "__main__":
    unittest.main()
