"""Run with python -B -m unittest benchmarks.reproduction.test_decimal."""

import runpy
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

# The filename is also a standard-library module. Always load this sibling explicitly.
d = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("decimal.py"))))


def tournament():
    rivals = [".01234", "0.1234", "01.234", "012.34", "0123.4"]
    return dict(
        nominal="01234",
        decision="01234",
        margin=1,
        blocked=[],
        minimum={"lower": 2, "upper": 3},
        losses={s: i for i, s in enumerate(["01234", *rivals])},
        rivals=[dict(rival=s, gap=i, lower=2, upper=3) for i, s in enumerate(rivals, 1)],
    )


def finding(status="supported"):
    return dict(
        status=status,
        kind="number",
        score=0.1,
        proposal=None,
        suggestion=None,
        guard=None,
        erased=None,
    )


def fixture(page):
    word = {"id": "r01c1", "box": [0, 1, 80, 21], "text": "01234"}
    capture = {e: {"r01c1": dict(text="01234", confidence=0.9)} for e in d.READERS}
    expected = d.controls(page, word, capture, [])
    observed = deepcopy(expected)
    observed.pop("extra")
    observed.update(rank=tournament(), unadapted=tournament())
    observed["locations"].update(
        rank="01234", rank_nominal="01234", unadapted="01234", unadapted_nominal="01234"
    )
    observed["methods"] = {t: {m: finding() for m in d.VERIFIERS} for t in d.TRACKS}
    return expected, observed


class Inputs(unittest.TestCase):
    def test_syntax_and_screen(self):
        for i in range(-1, 5):
            self.assertEqual(d.slot(d.put("00012", i)), i)
        for bad in ("12345.", "1.23.45", "1234", "123456", "1234٥", "1·2345", "-12345", "12345\n"):
            self.assertIsNone(d.slot(bad))
        self.assertEqual(d.screen("1.2000", "1.2000!"), "flagged")
        self.assertEqual(d.screen("1.2000!", "1.2001"), "flagged-disagreement")
        self.assertEqual(d.screen("1.2000", "12000"), "disagreement")
        self.assertEqual(d.screen("?", "?"), "unreadable")
        self.assertEqual(d.screen("1.2000", "1.2000"), "accepted")

    def test_ocr_uses_position_and_keeps_literal_claim(self):
        word = dict(id="w", text="01.234", box=[0, 1, 20, 10])
        answers = {e: {"w": dict(text="99.999", confidence=1.0)} for e in d.READERS}
        item = d.controls("p", word, answers, [])
        self.assertEqual(item["claims"]["marked"], "01.234")
        self.assertEqual(item["claims"]["ppocr"], "99.999")
        self.assertEqual(item["locations"]["consensus"], "01.234")
        answers["ppocr"]["w"]["text"] = "99,999"
        item = d.controls("p", word, answers, [])
        self.assertIsNone(item["locations"]["consensus"])
        word["text"] = "01234"
        item = d.controls("p", word, answers, [])
        self.assertIn(d.slot(item["claims"]["marked"]), [1, 2, 3, 4])

    def test_components_against_projection(self):
        ink = [(x, y) for x in (1, 10, 20, 30, 40) for y in range(10)]
        self.assertEqual(d.component(ink), -1)
        dot = [(x, y) for x in (4, 5) for y in (8, 9)]
        self.assertEqual(d.component(ink + dot), 1)
        big = [(x, y) for x in range(4, 8) for y in range(4, 10)]
        self.assertEqual(d.component(ink + big), -1)
        self.assertIsNone(d.projection(ink + big))
        self.assertEqual(d.projection(ink + big, shortest=True), 1)
        self.assertEqual(len(list(d.islands([(0, 0), (1, 1)]))), 1)

    def test_shortcuts_use_other_pages_only(self):
        rows = [fixture(page)[0] for page in ("a", "b", "c")]
        rows[0]["truth"] = ".01234"
        rows[0]["claims"]["bare"] = "81234"
        d.shortcuts(rows)
        self.assertIsNone(rows[0]["extra"]["leading_digit"])
        self.assertEqual(rows[0]["extra"]["x"], "81234")
        self.assertIsNone(rows[1]["extra"]["width"])

    def test_json_integrity(self):
        for bad in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}'):
            with self.assertRaises(ValueError):
                d.decode(bad)
        with self.assertRaises(ValueError):
            d.equal({"a": 1}, {"a": True})
        with self.assertRaises(ValueError):
            d.equal({"a": 0.89}, {"a": 0.9})


class Records(unittest.TestCase):
    def test_runtime_passes(self):
        rows = [fixture("p")[0]]
        jobs = [(t, m) for t in d.TRACKS for m in d.VERIFIERS]
        jobs.extend(("positions", m) for m in ("rank", "unadapted", "component"))
        timings = [
            dict(page="p", track=t, method=m, fields=1, elapsed=1.0, cpu=0.9) for t, m in jobs
        ]
        self.assertEqual(len(d.runtime(rows, timings)), 15)
        with self.assertRaises(ValueError):
            d.runtime(rows, timings[:-1])
        with self.assertRaises(ValueError):
            d.runtime(rows, timings + [timings[0]])
        timings[0]["cpu"] = -1
        with self.assertRaises(ValueError):
            d.runtime(rows, timings)

    def test_empty_and_repeated_fields(self):
        expected, actual = fixture("a")
        for saved in ([], [actual, actual], [dict(actual, page="b")]):
            with self.assertRaises(ValueError):
                d.bind([expected], saved)

    def test_mutations(self):
        expected, actual = fixture("a")
        for path, replacement in (
            (("box", 0), 1),
            (("confidence", "ppocr"), 0.7),
            (("claims", "marked"), "01234"),
            (("locations", "component"), "01234"),
            (("rank", "decision"), None),
            (("rank", "margin"), 0),
            (("rank", "rivals", 0, "gap"), 3),
            (("rank", "rivals", 0, "lower"), 1),
            (("rank", "rivals", 0, "rival"), "01.234"),
            (("rank", "losses"), {"01234": 1}),
            (("unadapted", "blocked"), ["unstable"]),
            (("methods", "marked", "guarded", "status"), "flag"),
            (("methods", "ppocr", "visual", "suggestion"), "01234"),
        ):
            with self.subTest(path=path):
                changed = deepcopy(actual)
                item = changed
                for k in path[:-1]:
                    item = item[k]
                item[path[-1]] = replacement
                with self.assertRaises(ValueError):
                    d.bind([expected], [changed])

    def test_ties_and_vetoes(self):
        item = tournament()
        item["losses"][".01234"] = 0
        item["rivals"][0].update(rival="01234", gap=0, lower=0, upper=0)
        item.update(
            margin=0, nominal=None, decision=None, blocked=["tie"], minimum=dict(lower=0, upper=0)
        )
        self.assertEqual(d.tournament(item, "01234", "site"), (None, None))
        item = tournament()
        item["rivals"][0]["lower"] = 1
        item.update(decision=None, blocked=["unstable"], minimum=dict(lower=1, upper=3))
        self.assertEqual(d.tournament(item, "01234", "site"), ("01234", None))
        rows = [dict(truth=s, rank=item) for s in ("01234", "01234", "01.234")]
        self.assertEqual(
            d.vetoes(rows, "rank"),
            dict(withdrawn_correct=2, withdrawn_errors=1, blocked={"unstable": 3}),
        )

    def test_guard(self):
        methods = {m: finding() for m in d.VERIFIERS}
        methods["guarded"].update(guard="margin", erased=2, status="flag", score=0.78)
        d.verify_status(methods, "test")
        methods["guarded"]["erased"] = 1
        with self.assertRaises(ValueError):
            d.verify_status(methods, "test")
        methods["guarded"].update(guard="opening", erased=None, status="abstain", score=0.40)
        d.verify_status(methods, "test")

    def test_end_to_end_synthetic_records(self):
        expected, saved = zip(*(fixture(str(i)) for i in range(5)), strict=True)
        data = d.compute(d.bind(expected, reversed(saved)))
        self.assertEqual(data["result"], "unevaluable")
        self.assertEqual(data["locations"]["rank"]["exact"], 5)
        self.assertEqual(data["tracks"]["marked"]["guarded"]["false_support"], 5)
        self.assertIsNone(data["tracks"]["high"]["table"]["ap"])
        self.assertEqual(data["sensitivity"]["delta_localization"]["valid"], 0)
        self.assertEqual(data["sensitivity"]["rank_coverage"]["percentiles"], [1.0, 1.0])


class Scoring(unittest.TestCase):
    def test_tied_scores_and_undefined(self):
        metrics = d.ranking([True, False, True], [1, 1, 0])
        self.assertAlmostEqual(metrics["ap"], 7 / 12)
        self.assertAlmostEqual(metrics["recall_at_10"], 0.075)
        self.assertAlmostEqual(metrics["effort_at_80"], 2.6 / 3)
        self.assertIsNone(d.ranking([False], [1])["ap"])

    def test_flags_and_supports(self):
        rows = []
        for status in ("flag", "supported", "abstain"):
            for bad in (True, False):
                r = fixture(str(len(rows)))[1]
                if bad:
                    r["truth"] = "0.1234"
                r["methods"]["bare"]["visual"] = dict(finding(status), proposal="0.1234")
                rows.append(r)
        totals = d.subset(rows, "bare")["visual"]
        for k in ("true_flags", "false_flags", "false_support", "undecided_errors", "localized"):
            self.assertEqual(totals[k], 1)
        self.assertEqual(totals["coverage"], 2 / 3)
        self.assertEqual(totals["selective_accuracy"], 1 / 2)
        self.assertEqual(totals["suggestions"], 0)

    def test_rates_include_abstentions(self):
        rows = [
            dict(truth=truth, locations={"m": pred})
            for truth, pred in (
                ("0.1234", "0.1234"),
                ("0.1234", None),
                ("0.1234", "01.234"),
                ("0.1234", "01234"),
                ("01234", "0.1234"),
                ("01234", "01234"),
                ("01234", None),
            )
        ]
        report = d.locate(rows, "m")
        self.assertEqual(report["integer_error"], 1 / 3)
        self.assertEqual(report["localization"], 1 / 4)
        self.assertEqual(report["wrong_slot"], 1)
        self.assertEqual(report["missed_as_integer"], 1)
        self.assertEqual(report["selective_accuracy"], 2 / 5)
        self.assertEqual(report["accuracy"], 2 / 7)

    def test_gates(self):
        base = dict(
            n=400,
            marked=200,
            integers=200,
            exact_marked=180,
            exact_integer=179,
            wrong_integer=1,
            decided=360,
            exact=359,
        )
        nominal = dict(n=400, exact=380)
        self.assertEqual(d.verdict(base, nominal)[0], "met")
        self.assertEqual(d.verdict(base, dict(nominal, exact=379))[0], "missed")
        self.assertEqual(d.verdict(dict(base, marked=149), nominal)[0], "unevaluable")
        for key, value in [
            ("exact_marked", 179),
            ("exact_integer", 169),
            ("wrong_integer", 3),
            ("decided", 359),
            ("exact", 356),
        ]:
            self.assertEqual(d.verdict({**base, key: value}, nominal)[0], "missed")

    def test_paired_draw_stream(self):
        # Reference is the byte array from default_rng(2341).multinomial(5, [.2]*5, 4000)
        # converted to uint8, with draw index first and pages in ascending ID order.
        stream = b"".join(bytes(row) for row in d.draws())
        self.assertEqual(
            d.sha(stream), "3adc25617dcf18c1be5b734f179855576ab17c544f1d40b96c2955611bcb1b92"
        )
        self.assertEqual(d.interval([]), {"valid": 0, "percentiles": None})


if __name__ == "__main__":
    unittest.main()
