"""Synthetic tests for the literal comparison. No benchmark predictions are read."""

import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import evaluate as ev

# truth, Vision, PP-OCR, Tesseract. Cover all eight exact/missed patterns.
CASES = [
    ("Ax", "Ax", "Ax", "Ax"),
    ("−1", "−1", "-1", "-1"),
    ("003", "3", "003", "3"),
    ("4.0", "4.0 ", "4", "4.0"),
    ("N", "", "N", "N"),
    ("e", None, "", "  "),
    ("Z", "Z", "Z", "z"),
    ("1", "1", "I", "1"),
]


def fixture(name, cases):
    def page(words):
        return {
            "id": name,
            "image": name + ".png",
            "sha256": hashlib.sha256(name.encode()).hexdigest(),
            "words": words,
        }

    source = page([{"id": str(i), "text": case[0]} for i, case in enumerate(cases)])
    captures = {}
    for column, engine in enumerate(ev.ENGINES, 1):
        result = page([])
        result["engine"] = engine
        result["version"] = "example"
        result["options"] = {**ev.SETTINGS, "cpu_stages": ["main"]}
        for i, case in enumerate(cases):
            text = case[column]
            word = {"id": str(i), "text": text or ""}
            if engine == "vision":
                if text is None:
                    word.update(status="error", error={"stage": "request"}, confidence=None)
                elif text:
                    part = {"text": text, "rect": [0, 0, 1, 1], "confidence": 0.7}
                    word.update(status="read", observations=[part], confidence=0.7)
                else:
                    word.update(status="empty", observations=[], confidence=None)
            result["words"].append(word)
        captures[engine] = result
    return source, captures


class Evaluation(unittest.TestCase):
    def setUp(self):
        a, first = fixture("a", CASES)
        b, second = fixture("b", [("V", "V", "v", "v")])
        self.pages = [a, b]
        self.captures = {key: [first[key], second[key]] for key in ev.ENGINES}

    def test_exact_counts_and_weighting(self):
        results = ev.compare(self.pages, self.captures)
        scores = results["pooled"]
        self.assertEqual(scores["fields"], 9)
        self.assertEqual(
            scores["readers"]["vision"],
            {"exact": 5, "accuracy": 5 / 9, "errors": 1, "empty": 1, "alone_exact": 2},
        )
        for key in ("ppocr", "tesseract"):
            self.assertEqual(scores["readers"][key]["exact"], 4)
            self.assertEqual(scores["readers"][key]["empty"], 1)
            self.assertEqual(
                scores["paired"][f"vision_vs_{key}"],
                {"wins": 3, "losses": 2, "both_exact": 2, "both_missed": 2},
            )
        self.assertEqual(results["pages"]["a"]["readers"]["vision"]["exact"], 4)
        self.assertEqual(results["pages"]["b"]["readers"]["vision"]["accuracy"], 1)

    def test_break_binding(self):
        for change in (
            lambda data: data["vision"].pop(),
            lambda data: data["ppocr"].reverse(),
            lambda data: data["tesseract"][0]["words"].reverse(),
            lambda data: data["ppocr"][0].update(engine="tesseract"),
            lambda data: data["vision"][0].update(sha256="0" * 64),
            lambda data: data["vision"][1].update(version="wrong"),
            lambda data: data["vision"][0]["options"].update(language_correction=True),
            lambda data: data["vision"][0]["words"][0].update(text="changed"),
            lambda data: data["vision"][0]["words"][0].update(confidence=0.35),
        ):
            data = deepcopy(self.captures)
            change(data)
            with self.assertRaises(ValueError):
                ev.compare(self.pages, data)

    def test_gate_boundary_and_configuration(self):
        relay, first = fixture("relay", [CASES[0]] * 24)
        nics, second = fixture("nics-01", [CASES[0]] * 94 + [CASES[4]] * 31)
        dev = [first["vision"], second["vision"]]

        def check():
            with (
                patch.object(ev, "load", side_effect=[([relay], ""), ([nics], "")]),
                patch.object(ev, "check_images"),
            ):
                return ev.check_dev(Path("."), dev, self.captures["vision"])

        self.assertEqual(check()["nics_nonempty"], 94)
        dev[1]["words"][93] = dict(dev[1]["words"][94], id="93")
        with self.assertRaisesRegex(ValueError, "coverage"):
            check()
        for page in dev:
            page["version"] = "other"
        with self.assertRaisesRegex(ValueError, "configurations"):
            check()

    def test_files_and_pins(self):
        root = Path("example").resolve()
        raw = {}
        release = {}

        def add(key, rows):
            filename = f"corpus/{key}.jsonl"
            data = "".join(json.dumps(row) + "\n" for row in rows).encode()
            raw[root / filename] = data
            release[key] = filename, hashlib.sha256(data).hexdigest()

        for name in ("a", "b"):
            raw[root / "corpus" / (name + ".png")] = name.encode()
        add("corpus", self.pages)
        for key in ev.ENGINES:
            add(key, self.captures[key])
        filename, digest = release.pop("vision")
        with (
            patch.object(ev, "RELEASE", release),
            patch.object(Path, "read_bytes", lambda path: raw[path]),
        ):
            result = ev.evaluate(root / filename, benchmarks=root, expected_sha256=digest)
            self.assertEqual(result["sha256"]["vision"], digest)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                ev.evaluate(root / filename, benchmarks=root, expected_sha256="0" * 64)
            raw[root / "corpus/a.png"] = b"changed"
            with self.assertRaisesRegex(ValueError, "Image hash"):
                ev.evaluate(root / filename, benchmarks=root)
            raw[root / "corpus/ppocr.jsonl"] += b" "
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                ev.evaluate(root / filename, benchmarks=root)


if __name__ == "__main__":
    unittest.main()
