"""Small controls for the table reader. These run without any image inference."""

import json
import unittest
from copy import deepcopy

from . import table as t


def example():
    claim = "1,453.0"
    answer = dict(
        status="abstain", kind="number", suggestion=None, score=0, proposal=None, masked=False
    )
    trial = dict(box=[0, 0, 8, 9], truth=claim, kind="clean", claim=claim)
    ocr = {k: dict(text=claim, confidence=0.9, glyph_scores=[0.85, 0.95]) for k in t.READERS}
    row = dict(
        id="a",
        box=trial["box"],
        truth=claim,
        alteration="clean",
        removed=".",
        removal_type="point",
        claims=dict(controlled=claim, clean=claim, omission="1,4530", ppocr=claim, tesseract=claim),
        confidence=dict(ppocr=0.9, tesseract=0.9),
        weakest=0.85,
        results={track: {m: answer.copy() for m in methods} for track, methods in t.ARMS.items()},
    )
    return row, trial, ocr


class TableChecks(unittest.TestCase):
    def test_real_development_rankings(self):
        """Use the earlier NICS ledger as an independent fixture for overlapping scores."""
        folder = t.B / "results/development"
        records = t.read(folder / "fields.jsonl")
        natural = {(r["id"], r["track"]): r for r in records}
        items = []
        for r in records:
            if r["track"] != "controlled":
                continue
            ocr = {k: natural[r["id"], k] for k in t.READERS}
            row = dict(
                truth=r["truth"],
                results={"controlled": {"visual": {"score": r["score"]}}},
                claims={"controlled": r["claim"], **{k: x["claim"] for k, x in ocr.items()}},
                confidence={k: x["confidence"] for k, x in ocr.items()},
            )
            items.append(t.observation(row, "controlled"))
        expected = json.loads((folder / "metrics.json").read_bytes())["controlled"]["methods"]
        self.assertEqual(len(items), 125)
        for method, old in (
            ("visual", "inkproof"),
            ("ppocr", "ppocr"),
            ("tesseract", "tesseract"),
            ("sum", "ocr_sum"),
        ):
            t.compare(t.rank(items, method), expected[old])

    def test_site_and_capture_mutations(self):
        row, trial, ocr = example()
        t.bind(row, trial, ocr)
        self.assertEqual(t.omit("−3,240·5"), ("−3,2405", "point", "·"))
        self.assertEqual(t.omit("-1,234"), ("-1234", "comma", ","))
        self.assertEqual(t.omit("+2"), ("2", "sign", "+"))
        for mutate in [
            lambda r: r["claims"].update(omission="1453.0"),
            lambda r: r["claims"].update(ppocr=""),
            lambda r: r.update(weakest=0.9),
            lambda r: r.update(box=[1, 1, 2, 2]),
            lambda r: r["results"]["omission"].pop("gap"),
            lambda r: r["results"]["clean"]["table"].update(suggestion="123"),
        ]:
            bad = deepcopy(row)
            mutate(bad)
            with self.assertRaises(AssertionError):
                t.bind(bad, trial, ocr)

    def test_shared_errors_and_point_scope(self):
        row, _, _ = example()
        row["results"]["omission"]["table"].update(kind="point", status="flag", proposal="1,45.30")
        self.assertEqual(t.point_locations([row]).get("other_gap"), 1)
        row["results"]["omission"]["table"].update(proposal="1,453·0")
        self.assertEqual(t.point_locations([row]).get("tested_gap"), 1)
        rows = []
        for text in ["", "3I", "31"]:
            item = deepcopy(row)
            item["claims"].update(ppocr=text, tesseract=text)
            rows.append(item)
        s = t.section(rows)
        self.assertEqual(
            [s[k]["errors"] for k in ("agreement", "high", "valid", "high_valid")], [2, 2, 1, 1]
        )
        self.assertEqual(s["paired"]["point"]["omitted"]["table"]["point_exact"], 0)

    def test_thresholds(self):
        alert = dict(
            precision=0.98,
            recall=0.7,
            false_correction_rate=0.005,
            coverage=0.5,
            selective_accuracy=0.99,
            ap=0.9,
        )
        pairs = dict(
            intact=dict(n=100, table=dict(false_flags=1)),
            omitted=dict(n=100, table=dict(recall=0.6)),
        )
        summary = dict(
            controlled=dict(table=alert, visual=dict(ap=0.8)),
            paired=dict(point=pairs),
            agreement=dict(errors=30, table=dict(precision=0.95, recall=0.5)),
        )
        by_series = dict(a=summary, b=deepcopy(summary))
        self.assertTrue(all(t.verdicts(summary, by_series).values()))
        by_series["b"]["controlled"]["visual"]["ap"] = 0.9
        alert["false_correction_rate"] = 0.006
        pairs["intact"]["n"] = pairs["omitted"]["n"] = 49
        summary["agreement"]["errors"] = 29
        self.assertEqual(
            t.verdicts(summary, by_series),
            dict(ranking=False, alert=False, selective=True, punctuation=None, agreement=None),
        )


if __name__ == "__main__":
    unittest.main()
