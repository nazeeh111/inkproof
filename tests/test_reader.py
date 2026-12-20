"""Pixel binding, selection and a two-crop optional PP-OCRv6 replay."""

from __future__ import annotations

import json
import math
import os
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from inkproof import conditional
from inkproof.reader import SeparatorReader

HERE = Path(__file__).resolve().parent
ALPHABET = ("", *"0123456789,.·X")


def frames(*rows):
    result = np.zeros((len(rows), len(ALPHABET)))
    for t, row in enumerate(rows):
        for c, p in row.items():
            result[t, ALPHABET.index(c)] = p / sum(row.values())
    return result


class ReaderTest(unittest.TestCase):
    """Exercise the actual frozen forward decoder with a fake network."""

    def setUp(self):
        self.pixels = np.arange(24, dtype=np.uint8).reshape(4, 6)
        self.outputs = frames({"1": 1}, {"": 1, ",": 1, ".": 1, "·": 1, "X": 4}, {"2": 1})
        self.inputs = []

        def init(reader, models):
            self.assertEqual(models, HERE)
            self.assertEqual(cv2.getNumThreads(), 1)
            self.assertEqual(os.environ["ORT_DISABLE_TELEMETRY"], "1")
            reader.alphabet = ALPHABET
            reader.settings = {"providers": ["CPUExecutionProvider"]}

        def infer(reader, image):
            self.assertEqual(cv2.getNumThreads(), 1)
            self.assertEqual(image.mode, "RGB")
            self.inputs.append(np.asarray(image))
            return self.outputs

        for name, method in (("__init__", init), ("infer", infer)):
            replacement = patch.object(conditional.PPReader, name, method)
            replacement.start()
            self.addCleanup(replacement.stop)

    def test_source_box_and_scores(self):
        reader = SeparatorReader(HERE)
        box = [1, 1, 5, 3]
        result = reader.read(self.pixels, 2, box=box, dpi=240)
        crop = self.pixels[1:3, 1:5]
        np.testing.assert_array_equal(self.inputs[0], np.repeat(crop[:, :, None], 3, axis=2))
        self.assertEqual(result["size"], [4, 2])
        self.assertEqual(result["sha256"], sha256(crop.tobytes()).hexdigest())
        self.assertEqual(result["origin"]["page_sha256"], sha256(self.pixels.tobytes()).hexdigest())
        self.assertEqual(result["origin"]["box"], box)
        self.assertEqual(result["origin"]["dpi"], 240)
        self.assertEqual(result["status"], "suggested")
        self.assertEqual(result["slot"], 1)
        self.assertEqual(result["top_slot"], 1)
        self.assertEqual(result["greedy"]["text"], "1X2")
        self.assertAlmostEqual(result["top_mass"], 0.75)
        self.assertAlmostEqual(result["grammar_log_mass"], math.log(0.5))
        np.testing.assert_allclose(result["slot_mass"], [0.25, 0.75])
        self.assertIn("circular", result["caveat"])
        json.dumps(result, allow_nan=False)
        result["settings"]["providers"].clear()
        again = reader.read(crop, 2)
        self.assertEqual(again["settings"]["providers"], ["CPUExecutionProvider"])
        self.assertEqual(again["sha256"], result["sha256"])

    def test_selection_preserves_frozen_winner(self):
        for name, value, reason in [
            ("min_grammar_mass", 0.51, "below_grammar_mass"),
            ("min_top_mass", 0.76, "below_top_mass"),
        ]:
            result = SeparatorReader(HERE, **{name: value}).read(self.pixels, 2)
            self.assertEqual(result["status"], "insufficient")
            self.assertEqual(result["reason"], reason)
            self.assertIsNone(result["slot"])
            self.assertEqual(result["top_slot"], 1)
            self.assertAlmostEqual(result["top_mass"], 0.75)
        # Inclusive lower bounds and a valid zero slot.
        self.outputs = frames({"1": 1}, {"": 1, "X": 1}, {"2": 1})
        result = SeparatorReader(HERE, min_top_mass=1, min_grammar_mass=0.5).read(self.pixels, 2)
        self.assertEqual(result["slot"], 0)
        self.assertEqual(result["slot_mass"], [1.0, 0.0])
        self.assertEqual(result["log_mass"], [math.log(0.5), None])

    def test_zero_mass_tie_and_no_contrast(self):
        reader = SeparatorReader(HERE)
        flat = reader.read(np.zeros_like(self.pixels), 2)
        self.assertEqual(flat["reason"], "no_contrast")
        self.assertIsNone(flat["slot"])
        self.assertEqual(flat["top_slot"], 1)
        self.outputs = frames({"1": 1}, {"": 1, ".": 1}, {"2": 1})
        tie = reader.read(self.pixels, 2)
        self.assertEqual(tie["reason"], "tie")
        self.assertIsNone(tie["slot"])
        self.assertEqual(tie["slot_mass"], [0.5, 0.5])
        self.outputs = frames({"X": 1})
        zero = reader.read(self.pixels, 2)
        self.assertEqual(zero["reason"], "zero_grammar_mass")
        for key in ("slot", "top_slot", "slot_mass", "grammar_log_mass", "top_mass", "entropy"):
            self.assertIsNone(zero[key])
        json.dumps(zero, allow_nan=False)

    def test_grammar_underflow_does_not_remove_the_distribution(self):
        self.outputs = frames({"1": 1}, {"2": 1}, *[{"": 1, "X": 10**20}] * 20)
        row = SeparatorReader(HERE, min_grammar_mass=1e-300).read(self.pixels, 2)
        self.assertEqual(row["reason"], "below_grammar_mass")
        self.assertEqual(row["slot_mass"], [1, 0])
        self.assertAlmostEqual(row["grammar_log_mass"], 20 * math.log(1e-20))

    def test_invalid_source_count_or_policy_stops_before_inference(self):
        for value in (True, "0.3", -0.01, math.inf, math.nan, 1.1):
            with self.assertRaises(ValueError):
                SeparatorReader(HERE, min_grammar_mass=value)
        reader = SeparatorReader(HERE)
        for count in (True, 1, 7, 3.0):
            with self.assertRaises(ValueError):
                reader.read(self.pixels, count)
        for box in ([False, 0, 2, 3], [0, 0, 0, 1], [-1, 0, 1, 1], [0, 0, 7, 1], [0, 0]):
            with self.assertRaises(ValueError):
                reader.read(self.pixels, 2, box=box)
        with self.assertRaises(ValueError):
            reader.read(self.pixels, 2, page=2)
        with self.assertRaises(ValueError):
            reader.read(self.pixels, 2, dpi=0)
        self.assertEqual(self.inputs, [])

    def test_already_serial_host_stays_serial(self):
        initial = cv2.getNumThreads()
        try:
            cv2.setNumThreads(0)
            SeparatorReader(HERE).read(self.pixels, 2)
            self.assertEqual(cv2.getNumThreads(), 1)
        finally:
            cv2.setNumThreads(0 if initial == 1 else initial)

    def test_restore_process_settings_even_on_bad_network_output(self):
        initial = cv2.getNumThreads()
        self.outputs = frames({"1": 1}) * 0.1
        with patch.dict(os.environ, {"ORT_DISABLE_TELEMETRY": "0"}):
            with self.assertRaisesRegex(ValueError, "probability distributions"):
                SeparatorReader(HERE).read(self.pixels, 2)
            self.assertEqual(os.environ["ORT_DISABLE_TELEMETRY"], "0")
            self.assertEqual(cv2.getNumThreads(), initial)


class OptionalRuntimeTest(unittest.TestCase):
    def test_invalid_model_rejected_before_onnx(self):
        with self.assertRaises(ValueError):
            SeparatorReader(Path(__file__))
        # Exercise the actual digest check using this test's local bytes.
        with patch.object(conditional, "MODEL", Path(__file__).name):
            with self.assertRaisesRegex(RuntimeError, "unverified"):
                SeparatorReader(HERE)

    def test_actionable_optional_dependency_error(self):
        missing = ModuleNotFoundError(name="onnxruntime")
        with patch.object(conditional, "PPReader", side_effect=missing):
            with self.assertRaisesRegex(RuntimeError, "optional onnxruntime"):
                SeparatorReader(HERE)

    @unittest.skipUnless(os.getenv("INKPROOF_PP_MODELS"), "requires pinned local PP-OCRv6")
    def test_published_gazette_failure_and_success(self):
        images = HERE.parent / "benchmarks/gazette/blind/images"
        reader = SeparatorReader(os.environ["INKPROOF_PP_MODELS"])
        # Both printed marks follow the first digit. Preserve the known miss.
        for key, n, winner, top, log_grammar in [
            ("da6cb9d72642f66f53127b4c0a62881b", 2, 0, 0.8823174, -4.9715826),
            ("00ab88dcc0b346b5f7d9bf37c7fb80d3", 3, 1, 0.9999163, -0.00011849),
        ]:
            row = reader.read(images / f"{key}.png", n)
            self.assertEqual(row["slot"], winner)
            self.assertEqual(row["top_slot"], winner)
            # Native interpolation differs across CPU builds. Both independently
            # observed baselines are in benchmarks/reproduction/READER.md.
            known = [(top, log_grammar)]
            if key.startswith("da6c"):
                known.append((0.887893, -5.11620))
            self.assertTrue(
                any(
                    abs(row["top_mass"] - a) < 2e-4 and abs(row["grammar_log_mass"] - b) < 2e-4
                    for a, b in known
                ),
                row,
            )
            self.assertAlmostEqual(sum(row["slot_mass"]), 1.0)
            self.assertEqual(row["settings"]["model_sha256"], conditional.MODEL_SHA256)
            self.assertEqual(row["settings"]["providers"], ["CPUExecutionProvider"])


if __name__ == "__main__":
    unittest.main()
