"""The model-independent input boundary can be checked offline."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from check_case import check_case
from coordinates import project
from fetch_models import download, verify
from PIL import Image
from recognize import read_record
from summarize import count
from to_claims import bind


class Inputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        Image.new("RGBA", (20, 10), (0, 0, 0, 0)).save(self.root / "i.png")
        self.page = {
            "id": "example",
            "image": "i.png",
            "words": [{"id": "w", "box": [1, 2, 20, 10]}],
        }

    def test_white_matte_half_open_box(self):
        _, sha, rgb, words = read_record(self.page, self.root)
        self.assertEqual(len(sha), 64)
        self.assertEqual(rgb.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(rgb.crop(words[0][1]).size, (19, 8))

    def test_reject_reference(self):
        self.page["words"][0]["text"] = "7"
        with self.assertRaisesRegex(ValueError, "never the transcription"):
            read_record(self.page, self.root)

    def test_invalid_box(self):
        for box in ([1, 2, 20, 12], [2, 2, 2, 2], [1, 2.0, 20, 10], [True, 1, 2, 3]):
            self.page["words"][0]["box"] = box
            with self.assertRaisesRegex(ValueError, "Invalid box"):
                read_record(self.page, self.root)

    def test_id_collision(self):
        self.page["words"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_record(self.page, self.root)

    def test_binding(self):
        self.page["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            read_record(self.page, self.root)

    def test_reject_outside_manifest(self):
        self.page["image"] = "../elsewhere.png"
        with self.assertRaisesRegex(ValueError, "inside"):
            read_record(self.page, self.root)

    def test_projection_removes_annotations(self):
        expected = {
            "id": "example",
            "image": "i.png",
            "words": [{"id": "w", "box": [1, 2, 20, 10]}],
        }
        self.page["words"][0].update(text="7", guesses=[1, 7])
        self.page.update(source="source with a possible answer", truths=["7"])
        self.assertEqual(project(self.page), expected)

    def test_digest_failure_leaves_no_download(self):
        dest = self.root / "models"
        with (
            patch("builtins.print"),
            patch("urllib.request.urlopen", return_value=io.BytesIO(b"not an ONNX model")),
        ):
            with self.assertRaisesRegex(ValueError, "Digest mismatch"):
                download(dest, "ppocr")
        self.assertEqual(list(dest.iterdir()), [])

    def test_tampered_engine_never_runs(self):
        path = self.root / "tesseract-core-simd-lstm.js"
        path.write_text("process.exit(0)")
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            verify(self.root, "tesseract")
        with self.assertRaisesRegex(RuntimeError, "overwrite"):
            download(self.root, "tesseract")
        self.assertEqual(path.read_text(), "process.exit(0)")

    def test_captured_pair(self):
        details = check_case(Path(__file__).parent / "relay")
        self.assertEqual(details["changed_pixels"], 46)
        self.assertEqual(details["difference_box_page"], [736, 488, 745, 497])
        self.assertEqual(
            details["image_sha256"],
            "6bc77da472d46d0d7c3eba250fcb27cdf2b9627046be1d8d1d28a7fe0736d1f5",
        )

    def test_independent_capture_to_claims(self):
        root = Path(__file__).parent / "relay"
        outputs = [
            bind(root / "pages.jsonl", root / f"{engine}.jsonl")
            for engine in ("ppocr", "tesseract")
        ]
        self.assertEqual(*outputs)
        self.assertTrue(all(set(w) == {"id", "box", "text"} for w in outputs[0]["words"]))
        self.assertEqual(outputs[0]["words"][7]["text"], "147")

    def test_mismatched_page(self):
        root = Path(__file__).parent / "relay"
        row = json.loads((root / "ppocr.jsonl").read_text(encoding="utf-8"))
        row["sha256"] = "0" * 64
        dest = self.root / "mismatched.json"
        dest.write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError, "checksum"):
            bind(root / "pages.jsonl", dest)

    def test_selection_sweep(self):
        directory = Path(__file__).parent / "sweep"
        ref = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(count(directory), ref)
