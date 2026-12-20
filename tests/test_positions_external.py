"""Checks with hand-built receipts, complete binary-mask oracles and no SDK import."""

import base64
import hashlib
import json
import random
import unittest
from functools import reduce
from itertools import groupby
from operator import or_

from tools import check_positions as checker


def encoded(data):
    return base64.b64encode(data).decode()


def mask(bits):
    return encoded(int(bits + "0" * (-len(bits) % 8), 2).to_bytes((len(bits) + 7) // 8, "big"))


def example():
    # Left point, two columns of paper, right digit. The no-point hypothesis
    # must erase three samples or bridge both blank columns.
    bits = "0001" * 4 + "1001" * 3
    raw = bytes(0 if b == "1" else 255 for b in bits)
    return {
        "schema": "inkproof.positions/1",
        "size": [4, 7],
        "source": encoded(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "levels": [0, 255],
        "digits": 1,
        "style": "baseline",
        "budget": 1,
        "uncertain": 0,
        "zones": {"body": [1, 6], "point": [2, 7], "max_width": 5, "vertical_extent": [0, 7]},
        "trials": [
            {"position": -1, "distance": 2, "spans": [[0, 4]], "mask": mask("0111" + bits[4:])},
            {"position": 0, "distance": 0, "spans": [[0, 1], [3, 4]], "mask": mask(bits)},
        ],
        "status": "unique",
        "reason": "only_compatible_position",
        "compatible": [0],
        "position": 0,
        "separation": {
            "anchors": [[[0, 4], [0, 5]], [[3, 0], [3, 1]]],
            "barriers": [[1, 2]],
            "observations": 18,
        },
    }


def valid_masks():
    # Exhaust *every* 3x5 binary raster. Use column-major bits in this oracle.
    # Hold the geometry fixed to isolate the DP from the height precondition.
    masks = {(n, slot): [] for n in (1, 2) for slot in range(-1, n)}
    for bits in range(1 << 15):
        columns = [(bits >> (3 * x)) & 7 for x in range(5)]
        runs = [list(group) for dark, group in groupby(columns, bool) if dark]
        for (n, slot), valid in masks.items():
            if len(runs) != n + (slot >= 0):
                continue
            for i, run in enumerate(runs):
                if i == slot:
                    if len(run) > 2 or sum(col.bit_count() for col in run) < 3:
                        break
                elif reduce(or_, run) & 6 != 6:
                    break
            else:
                valid.append(bits)
    return list(masks.values())


class PositionsExternalTest(unittest.TestCase):
    def test_every_small_mask(self):
        valid = valid_masks()
        area = {"body": [1, 3], "point": [0, 3], "max_width": 2}
        rng = random.Random(873)
        for _ in range(40):
            source = rng.choices([0, 10, 100, 200, 255], k=15)
            raw = bytes(source[3 * x + y] for y in range(3) for x in range(5))
            dark = sum(1 << i for i, v in enumerate(source) if v <= 10)
            white = sum(1 << i for i, v in enumerate(source) if v >= 200)
            expected = [
                min(((dark & ~m) | (white & m)).bit_count() for m in choices) for choices in valid
            ]
            actual = [d for n in (1, 2) for d in checker.distances(raw, 5, [10, 200], area, n)]
            self.assertEqual(expected, actual)

    def test_crop_and_tied_masks(self):
        d = example()
        raw = base64.b64decode(d["source"])
        self.assertEqual(checker.check(d, raw), [2, 0])
        with self.assertRaisesRegex(ValueError, "crop"):
            checker.check(d, raw[::-1])
        # A different bridge location has the same true minimum.
        d["trials"][0]["mask"] = mask("0001" * 4 + "1001" * 2 + "1111")
        self.assertEqual(checker.check(d), [2, 0])
        del d["separation"]
        d.update(budget=2, position=None, status="abstain", reason="ambiguous", compatible=[-1, 0])
        self.assertEqual(checker.check(d), [2, 0])

    def test_tampering(self):
        for path, bad in [
            (("other",), 0),
            (("sha256",), "f" * 64),
            (("size",), [2, 14]),
            (("uncertain",), 1),
            (("zones", "body"), [0, 6]),
            (("zones", "max_width"), 5.0),
            (("levels",), [255, 0]),
            (("budget",), True),
            (("trials",), []),
            (("trials", 0, "distance"), 3),
            (("trials", 1, "position"), -1),
            (("trials", 0, "spans"), [[0, 1]]),
            (("trials", 1, "mask"), "ERGZkQ=="),
            (("trials", 1, "mask"), "ERGZkB=="),
            (("trials", 0, "mask"), "ERGZkA=="),
            (("compatible",), [False]),
            (("position",), -1),
            (("reason",), "ambiguous"),
            (("separation", "observations"), 17),
            (("separation", "barriers"), [[1, 1]]),
            (("separation", "anchors", 0), [[0, 4], [0, 4]]),
            (("separation", "anchors", 0, 1), [0, 0]),
        ]:
            with self.subTest(path=path, bad=bad):
                d = example()
                at = d
                for part in path[:-1]:
                    at = at[part]
                at[path[-1]] = bad
                with self.assertRaises(ValueError):
                    checker.check(d)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"outer":{"k":1,"k":1}}', object_pairs_hook=checker.unique_fields)

    def test_feasible_more_expensive_explanation(self):
        d = example()
        # Erasing the entire point costs three. The mask is feasible and the
        # decision unchanged, but there exists a cheaper one-run explanation.
        d["trials"][0].update(distance=3, spans=[[3, 4]], mask=mask("0001" * 7))
        with self.assertRaisesRegex(ValueError, "minimum"):
            checker.check(d)

    def test_unreachable_and_short(self):
        d = example()
        del d["separation"]
        d.update(digits=3, position=None, status="abstain", reason="outside_model", compatible=[])
        d["trials"] = [{"position": j, "distance": None, "spans": []} for j in range(-1, 3)]
        self.assertEqual(checker.check(d), [None] * 4)
        del d["zones"], d["uncertain"]
        raw = bytes([255] * 28)
        d.update(
            source=encoded(raw), sha256=hashlib.sha256(raw).hexdigest(), reason="short", trials=[]
        )
        self.assertEqual(checker.check(d), [])

    def test_height_trimming(self):
        # Exactly 100 dark pixels. Remove the top and bottom outlier independently.
        raw = bytes([0] + [255] * 27 + [0] * 98 + [255] * 27 + [0])
        self.assertEqual(
            checker.zones(raw, 14, 0, "raised"),
            {"vertical_extent": [2, 9], "body": [3, 8], "point": [1, 7], "max_width": 5},
        )
        self.assertEqual(checker.zones(raw, 14, 0, "baseline")["point"], [4, 10])

    def test_nonpoint_anchor_exclusion(self):
        raw = bytes([0, 255, 255, 255, 255, 255, 0] * 4 + [0, 255, 255, 0, 255, 255, 0] * 3)
        proof = {
            "anchors": [[[0, 0], [0, 1]], [[3, 5], [3, 6]], [[6, 0], [6, 1]]],
            "barriers": [[1, 2], [4, 5]],
            "observations": 34,
        }
        args = (proof, raw, 7, [0, 255], {"point": [2, 7]}, 2, 1, 1)
        checker.check_separation(*args)
        proof["anchors"][0][1] = [0, 2]
        with self.assertRaisesRegex(ValueError, "exclude"):
            checker.check_separation(*args)

    def test_minimum_count_evidence(self):
        # Exhaust observation subsets and all count-only rivals on 2-row inputs.
        for source, width, n, k in [(0b11000011, 4, 1, 1), (0b0100110010, 5, 2, 0)]:
            rivals = []
            for bits in range(1 << (2 * width)):
                columns = [bool((bits >> (2 * x)) & 3) for x in range(width)]
                if sum(dark for dark, _ in groupby(columns)) <= n:
                    rivals.append(bits ^ source)
            minimum = min(
                seen.bit_count()
                for seen in range(1 << (2 * width))
                if all((changes & seen).bit_count() > k for changes in rivals)
            )
            self.assertEqual(minimum, (k + 1) * (2 * n + n + 1))


if __name__ == "__main__":
    unittest.main()
