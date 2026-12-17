"""Failure cases for the independent Fort William replay. No external dependencies."""

import hashlib
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import boundary as b
else:
    import boundary as b


def method(status="supported", proposal=None, score=0):
    return dict(
        status=status, proposal=proposal, score=score, suggestion=None, guard=None, erased=None
    )


def record(error=True, status="supported", paired=False):
    return dict(
        page="p",
        claim="007",
        truth="·007" if error else "007",
        methods={name: method(status) for name in (b.METHODS if paired else b.BASE)},
        reads=dict.fromkeys(b.READERS, "007"),
        confidence=dict.fromkeys(b.READERS, 0.9),
        controls=dict.fromkeys(b.CONTROLS, False),
    )


class Replay(unittest.TestCase):
    def test_tied_thresholds_and_effort(self):
        rows = [record(), record(False), record()]
        rows[-1]["methods"]["visual"]["score"] = -1

        def score(r):
            return r["methods"]["visual"]["score"]

        got = b.ranked(rows, score)
        self.assertEqual(got, b.ranked(rows[::-1], score))
        self.assertAlmostEqual(got["ap"], 7 / 12)
        self.assertAlmostEqual(got["effort_at_80"], 13 / 15)
        self.assertAlmostEqual(got["recall_at_10"], 0.075)
        self.assertIsNone(b.ranked([record(False)], score)["ap"])

    def test_confusion_and_suggestions(self):
        rows = [
            record(flag, status)
            for flag in (False, True)
            for status in ("flag", "supported", "abstain")
        ]
        rows[0]["methods"]["table"]["suggestion"] = ".007"
        rows[3]["methods"]["table"]["suggestion"] = "·007"
        c = b.counts(rows, "table")
        self.assertEqual((c["false_support"], c["false_flags"], c["undecided_errors"]), (1, 1, 1))
        self.assertEqual(
            (c["coverage"], c["selective_accuracy"], c["recall"]), (2 / 3, 1 / 2, 1 / 3)
        )
        self.assertEqual((c["suggestion_precision"], c["false_correction_rate"]), (1 / 2, 1 / 3))

    def test_safety_minima_and_both_inclusive_cutoffs(self):
        rows = [record(i < 10) for i in range(60)]
        for i in [0, 1, 2, 3, 4, 10]:
            rows[i]["methods"]["guarded"]["status"] = "abstain"
        self.assertEqual(b.safety(rows)["result"], "met")
        self.assertEqual(b.safety(rows[1:])["result"], "unevaluable")
        self.assertEqual(b.safety(rows[:-1])["result"], "unevaluable")
        rows[11]["methods"]["guarded"]["status"] = "flag"
        self.assertEqual(b.safety(rows)["result"], "missed")
        rows[11]["methods"]["guarded"]["status"] = "supported"
        rows[0]["methods"]["guarded"]["status"] = "supported"
        self.assertEqual(b.safety(rows)["result"], "missed")

    def test_intervention_cutoffs(self):
        self.assertEqual(b.target(100, 70, 1, 1, 100), "met")
        for hits, halo, dust in [(69, 0, 0), (100, 2, 0), (100, 0, 2)]:
            self.assertEqual(b.target(100, hits, halo, dust, 100), "missed")
        self.assertEqual(b.target(99, 99, 0, 0, 100), "unevaluable")
        self.assertEqual(b.target(29, 29, 0, 0, 30), "unevaluable")
        self.assertEqual(b.target(30, 21, 0, 0, 30), "met")
        self.assertEqual(b.target(30, 30, 0, 1, 30), "missed")

    def test_literal_agreement(self):
        rows = {i: record() for i in range(6)}
        rows[1]["reads"]["ppocr"] = "·007"
        rows[1]["reads"]["tesseract"] = ".007"
        rows[2]["reads"] = dict.fromkeys(b.READERS, "")
        rows[3]["reads"] = dict.fromkeys(b.READERS, "008")
        rows[4]["confidence"]["tesseract"] = 0.899999
        rows[5]["confidence"]["ppocr"] = None
        self.assertEqual(b.agreements(rows), {0, 3, 4, 5})
        self.assertEqual(b.agreements(rows, True), {0, 3})
        self.assertEqual(b.agreements(rows, True, True), {0})

    def test_localization_and_negative_pairing(self):
        tracks = {arm: {i: record(arm == "point", paired=True) for i in range(4)} for arm in b.ARMS}
        for i, point in tracks["point"].items():
            point["methods"]["guarded"] = method("flag", ["·007", ".007", "·008", ".007"][i])
        tracks["point"][3]["methods"]["guarded"]["status"] = "abstain"
        tracks["halo"][1]["methods"]["guarded"] = method("flag", "009")
        tracks["halo"][1]["reads"]["ppocr"] = "009"
        tracks["dust"][2]["methods"]["guarded"] = method("flag", "·007")
        selected = b.agreements(tracks["point"], True, True)
        g = b.matched(tracks, selected, None)["guarded"]
        self.assertEqual(
            (g["point"], g["localized"], g["halo"], g["dust"], g["all_three_correct"]),
            (3, 2, 1, 1, 1),
        )
        self.assertEqual(g["point_decisions"]["exact_repairs"], 0)

    def test_guard_constraints(self):
        methods = record()["methods"]
        methods["table"]["status"] = "abstain"
        with self.assertRaisesRegex(ValueError, "new support"):
            b.validate(methods, False, "s")
        methods["guarded"].update(status="flag", guard="margin", erased=1)
        with self.assertRaisesRegex(ValueError, "threshold"):
            b.validate(methods, False, "s")
        methods["guarded"]["erased"] = 2
        b.validate(methods, False, "s")
        methods["table"]["suggestion"] = "001"
        with self.assertRaisesRegex(ValueError, "suggestion"):
            b.validate(methods, False, "s")

    def test_ink_geometry(self):
        patch = [bytearray([255]) * 28 for _ in range(20)]
        for row in patch[1:19]:
            for x in (1, 11, 17, 23):
                row[x : x + 3] = bytes(3)
        for row in patch[8:11]:
            row[6:9] = bytes(3)
        meta, rasters, controls = b.triplet(patch, "example")
        self.assertEqual(meta["offset"], [6, 1, 26, 19])
        self.assertEqual(meta["mark"], [0, 7, 3, 10])
        for arm, img in rasters.items():
            pixels = b"".join(img)
            self.assertEqual((pixels.count(0), pixels.count(170)), (162, 9))
            self.assertEqual(controls[arm], dict(central=arm == "point", isolated=arm != "halo"))
        for row in patch[8:11]:
            row[6:9] = bytes([255]) * 3
        for row in patch[1:4]:
            row[6:9] = bytes(3)
        self.assertEqual(b.triplet(patch, "example"), "overlap")
        patch[2][4:6] = bytes(2)
        self.assertEqual(b.triplet(patch, "example"), "spans")

    def test_capture_integrity(self):
        jobs = {"p": dict(sha256="pin", words=[dict(id="q")])}
        w = dict(id="q", text="", confidence=0)
        page = dict(id="p", engine="tesseract", sha256="pin", words=[w])
        with patch.object(b, "load", return_value={"p": page}):
            self.assertEqual(b.captures("tesseract", None, jobs)["p", "q"]["text"], "")
            page["sha256"] = "wrong"
            with self.assertRaises(ValueError):
                b.captures("tesseract", None, jobs)
            page["sha256"] = "pin"
            page["words"].append(w)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                b.captures("tesseract", None, jobs)

    def test_denominators_and_ids(self):
        with self.assertRaises(ValueError):
            b.check({"n": True}, {"n": 1}, "summary")
        with self.assertRaises(ValueError):
            b.check({"n": 30}, {"n": 31}, "summary")
        file = Mock()
        file.read_bytes.return_value = b'{"page":"p","id":"x"}\n' * 2
        with self.assertRaisesRegex(ValueError, "duplicate"):
            b.load(file, "page", "id")

    def test_page_draws(self):
        # uint8 bytes of default_rng(871).multinomial(6, [1/6]*6, 4000).
        digest = hashlib.sha256(bytes(k for draw in b.draws() for k in draw)).hexdigest()
        self.assertEqual(digest, "cbb83d3f261da88a9e06076c8bd543bcad4838b0b8250871b8576ae0b0c32f18")
        self.assertEqual(b.band(range(6), []), dict(valid=0, percentiles=None))
        band = b.band(range(6), [(0, -1, 2)])
        self.assertTrue(0 < band["valid"] < 4000)
        self.assertEqual(band["percentiles"], [-0.5, -0.5])

    def test_six_page_join(self):
        pages, jobs, sites, controls, rows, times = {}, {}, {}, {}, {}, {}
        ocr = {e: {} for e in b.READERS}
        field = dict(id="q", box=[1, 2, 23, 30])
        for i in range(6):
            p = str(i)
            pages[p] = dict(id=p, words=[dict(**field, text="9·007")])
            sites[p, "q"] = dict(symbol="·", digits="007")
            controls[p, "q"] = {}
            for t in b.NATURAL + b.ARMS:
                paired = t in b.ARMS
                job = p + "-" + t if paired else p
                jobs[job] = dict(words=[field])
                r = record(t == "point", paired=paired)
                r.update(**field, page=p, track=t)
                if paired:
                    if t == "point":
                        r["methods"]["guarded"].update(
                            status="flag", proposal="·007", guard="margin", erased=2
                        )
                        if i == 4:
                            r["confidence"]["tesseract"] = 0.89
                    if t == "halo" and i == 0 or t == "point" and i == 5:
                        r["reads"]["tesseract"] = "07"
                        r["controls"]["tesseract"] = True
                    controls[p, "q"][t] = dict(isolated=t != "halo", central=t == "point")
                    r["controls"].update(controls[p, "q"][t])
                else:
                    del r["controls"]
                    r.update(
                        truth="9·007", reads=dict(ppocr="9.007", tesseract="9.007" if i < 3 else "")
                    )
                    if t == "controlled":
                        r.update(claim="9·007", kind="clean")
                    else:
                        r["claim"] = r["reads"][t]
                rows[p, "q", t] = r
                for e in b.READERS:
                    ocr[e][job, "q"] = dict(text=r["reads"][e], confidence=r["confidence"][e])
                for m in r["methods"]:
                    times[p, t, m] = dict(cpu=1, elapsed=1, fields=1)

        def bind():
            with patch.object(b, "load", side_effect=[rows.copy(), times.copy()]):
                return b.bind(b.Path("."), pages, jobs, sites, controls, ocr)

        report = b.metrics(bind(), sorted(pages))
        self.assertEqual(report["natural"]["tesseract"]["errors"], 6)
        self.assertEqual(report["natural"]["agreement"]["n"], 3)
        groups = report["matched"]
        self.assertEqual(
            [groups[k]["n"] for k in ("all", "agreement", "high_agreement")], [6, 5, 4]
        )
        self.assertEqual(groups["high_agreement"]["tesseract"]["halo"], 1)
        self.assertEqual(groups["high_agreement"]["guarded"]["localized"], 4)
        self.assertEqual(groups["high_agreement"]["result"], "unevaluable")
        rows["0", "q", "ppocr"]["truth"] = "9.007"
        with self.assertRaisesRegex(ValueError, "truth"):
            bind()


if __name__ == "__main__":
    unittest.main()
