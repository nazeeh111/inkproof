"""Stand-alone exposure tests, with a hand-constructed pair of threshold witnesses."""

import base64
import hashlib
import unittest

from tools import check_exposure as checker
from tools import check_positions as positions


def encode(raw):
    return base64.b64encode(raw).decode()


def packed(mask):
    data = bytearray((len(mask) + 7) // 8)
    for i, dark in enumerate(mask):
        if dark:
            data[i // 8] |= 128 >> (i % 8)
    return encode(data)


def confusing():
    # A bridge of gray 160 joins a mark of gray 180 to the vertical stroke.
    raw = bytearray([240] * 196)
    for y in range(1, 13):
        raw[y * 14 + 10 : y * 14 + 12] = bytes([20, 20])
    for y in range(9, 12):
        raw[y * 14 + 2] = 180
    raw[45:52] = bytes([160] * 7)
    body = packed([v == 20 for v in raw])
    one_break = packed([v <= 180 and i != 45 for i, v in enumerate(raw)])
    return {
        "schema": "inkproof.exposure/1",
        "source": encode(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": [14, 14],
        "digits": 1,
        "budget": 0,
        "style": "baseline",
        "drift": 0,
        "levels": [130, 211],
        "zones": {"body": [3, 11], "point": [5, 14], "max_width": 8, "vertical_extent": [1, 13]},
        "uncertain": 10,
        "thresholds": [130, 210],
        "interval_solves": 5,
        "level_classes": 3,
        "cover": [[130, 159, [0, 3]], [160, 179, [0, 3]], [180, 210, [0, 1]]],
        "status": "unique",
        "compatible": [-1],
        "reason": "only_compatible_position",
        "position": -1,
        "trials": [
            {
                "position": -1,
                "distance": 0,
                "free_distance": 0,
                "threshold": 130,
                "spans": [[10, 12]],
                "mask": body,
            },
            {
                "position": 0,
                "distance": 1,
                "free_distance": 0,
                "threshold": 180,
                "spans": [[2, 3], [4, 12]],
                "mask": one_break,
            },
        ],
    }


class ExposureCertificateTest(unittest.TestCase):
    def test_single_cutoff_per_hypothesis(self):
        d = confusing()
        raw = base64.b64decode(d["source"])
        self.assertEqual(checker.tonal_band(raw), [108, 165])
        self.assertEqual(checker.check(d, raw), [0, 1])
        with self.assertRaisesRegex(ValueError, "tonal"):
            checker.check(d, require_tonal_band=True)
        with self.assertRaisesRegex(ValueError, "crop"):
            checker.check(d, raw[::-1])
        # The producer's particular winning cutoff is immaterial.
        d["trials"][1]["threshold"] = 210
        self.assertEqual(checker.check(d), [0, 1])
        d["trials"][1]["threshold"] = 179
        with self.assertRaisesRegex(ValueError, "mask cost"):
            checker.check(d)

    def test_truthful_but_insufficient_lower_bound(self):
        d = confusing()
        d.update(interval_solves=1, cover=[[130, 210, [0, 0]]])
        with self.assertRaisesRegex(ValueError, "cover fails"):
            checker.check(d)
        # Make the new claimed minimum agree with the weak bound, and give a
        # mask attaining it only when the bridge and dot can vary independently.
        raw = base64.b64decode(d["source"])
        d["trials"][1].update(
            distance=0, spans=[[2, 3], [10, 12]], mask=packed([v in (20, 180) for v in raw])
        )
        d.update(compatible=[-1, 0], reason="ambiguous", position=None, status="abstain")
        with self.assertRaisesRegex(ValueError, "mask cost"):
            checker.check(d)

    def test_one_level_changes_compatibility(self):
        d = confusing()
        d.update(
            drift=10,
            thresholds=[140, 200],
            interval_solves=7,
            level_classes=4,
            cover=[[140, 149, [0, 3]], [150, 169, [0, 3]], [170, 189, [0, 1]], [190, 200, [0, 1]]],
        )
        d["trials"][0]["threshold"] = 140
        d["trials"][1]["threshold"] = 170
        self.assertEqual(checker.check(d), [0, 1])

        d.update(
            drift=11,
            thresholds=[141, 199],
            level_classes=5,
            cover=[[141, 148, [0, 3]], [149, 168, [0, 3]], [169, 170, [0, 0]], [171, 199, [0, 1]]],
            compatible=[-1, 0],
            reason="ambiguous",
            position=None,
            status="abstain",
        )
        d["trials"][0]["threshold"] = 141
        raw = base64.b64decode(d["source"])
        d["trials"][1].update(
            distance=0,
            threshold=169,
            spans=[[2, 3], [10, 12]],
            mask=packed([v in (20, 180) for v in raw]),
        )
        self.assertEqual(checker.check(d), [0, 0])
        # Check each interval against every threshold, even the pruned final one.
        for left, right, bounds in d["cover"]:
            for q in range(left, right + 1):
                scores = positions.distances(raw, 14, [q - 11, q + 12], d["zones"], 1)
                for bound, exact in zip(bounds, scores, strict=True):
                    self.assertLessEqual(bound, exact)

    def test_tampering(self):
        for path, bad in [
            (("cover", 0, 2, 1), 4),  # fabricated bound away from the winning interval
            (("cover", 0, 2, 1), 2),
            (("cover", 0, 2), [0]),
            (("cover", 1, 0), 159),
            (("cover", 1, 0), 161),
            (("cover", 2, 1), 209),
            (("cover", 0, 0), 131),
            (("cover", 2, 1), 211),
            (("cover", 0, 2, 0), False),
            (("level_classes",), 4),
            (("interval_solves",), 7),
            (("thresholds",), [130, 209]),
            (("drift",), 1),
            (("drift",), False),
            (("trials", 1, "threshold"), 211),
            (("trials", 1, "threshold"), 180.0),
            (("trials", 1, "free_distance"), 1),
            (("trials", 1, "spans"), [[10, 12]]),
            (("trials", 0, "position"), 0),
            (("trials", 0, "extra"), 1),
            (("sha256",), "a" * 64),
            (("source",), ""),
            (("unknown",), "extra"),
            (("zones", "body"), [4, 10]),
            (("uncertain",), 9),
            (("compatible",), [0]),
            (("status",), "abstain"),
            (("reason",), "ambiguous"),
            (("budget",), 1),
        ]:
            with self.subTest(path=path, bad=bad):
                d = confusing()
                node = d
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = bad
                with self.assertRaises(ValueError):
                    checker.check(d)

    def test_single_threshold_and_unreachable_slots(self):
        d = confusing()
        raw = bytes(7)
        d.update(
            size=[1, 7],
            sha256=hashlib.sha256(raw).hexdigest(),
            source=encode(raw),
            levels=[0, 1],
            thresholds=[0, 0],
            interval_solves=1,
            level_classes=1,
            uncertain=0,
            cover=[[0, 0, [0, None]]],
            zones={"body": [1, 6], "point": [2, 7], "max_width": 5, "vertical_extent": [0, 7]},
        )
        d["trials"][0].update(mask=packed([True] * 7), threshold=0, spans=[[0, 1]])
        d["trials"][1] = dict(
            position=0, distance=None, free_distance=None, spans=[], threshold=None
        )
        self.assertEqual(checker.check(d), [0, None])
        d["trials"][1]["threshold"] = 0
        with self.assertRaisesRegex(ValueError, "impossible"):
            checker.check(d)

    def test_empty_decision_and_short(self):
        d = confusing()
        for key in ("cover", "level_classes", "interval_solves", "zones", "uncertain"):
            del d[key]
        d.update(status="abstain", position=None, reason="short", trials=[], compatible=[])
        with self.assertRaises(ValueError):
            checker.check(d)
        raw = bytes([240] * 196)
        d.update(source=encode(raw), sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(checker.check(d), [])
        d.update(levels=None, reason="low_contrast")
        with self.assertRaisesRegex(ValueError, "fixed levels"):
            checker.check(d)


if __name__ == "__main__":
    unittest.main()
