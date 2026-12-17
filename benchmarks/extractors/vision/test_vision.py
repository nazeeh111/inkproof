"""Check the public development gate and worker boundary without a macOS SDK."""

import base64
import io
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from run import inputs, summary, viable

import reader


class VisionChecks(unittest.TestCase):
    def test_gate(self):
        result = {
            "relay": {"fields": 24, "errors": 0},
            "nics-01": {"fields": 125, "errors": 0, "nonempty": 93},
        }
        self.assertFalse(viable(result))
        result["nics-01"]["nonempty"] = 94
        self.assertTrue(viable(result))
        result["relay"]["errors"] = 1
        self.assertFalse(viable(result))

    def test_native_results(self):
        parts = [
            {"text": "1", "confidence": 0.9375000596046448, "rect": [0.6, 0.1, 0.2, 0.5]},
            {"text": "−", "confidence": 0.2, "rect": [0.2, 0.2, 0.2, 0.5]},
        ]
        single = reader.reading({"observations": parts[:1]})
        self.assertEqual(single["confidence"], parts[0]["confidence"])
        row = reader.reading({"observations": parts})
        self.assertEqual(row["text"], "−1")
        self.assertEqual(row["observations"], parts)
        self.assertIsNone(row["confidence"])

    def test_public_inputs(self):
        for root, record, name, count in inputs():
            page, _, _, fields = reader.read_record(record, root)
            self.assertEqual((page, len(fields)), (name, count))
            self.assertTrue(all(set(w) == {"id", "box"} for w in record["words"]))

    def test_pixels_only_and_failures(self):
        root, record, _, _ = next(inputs())
        record["words"] = record["words"][:2]
        process = Mock()
        native = [{"observations": []}, {"error": {"stage": "recognition", "code": 8}}]
        with patch.object(reader, "receive", side_effect=native):
            page = reader.measure((process, {}), record, root)
        self.assertEqual([w["status"] for w in page["words"]], ["empty", "error"])
        self.assertEqual([w["text"] for w in page["words"]], ["", ""])
        self.assertEqual([w["id"] for w in page["words"]], [w["id"] for w in record["words"]])
        stats = summary(page)
        self.assertEqual((stats["errors"], stats["empty"], stats["nonempty"]), (1, 1, 0))
        data = process.stdin.write.call_args_list[0].args[0]
        with Image.open(io.BytesIO(base64.b64decode(data))) as crop:
            self.assertEqual(crop.height, 68)
            self.assertEqual(crop.getpixel((9, 9)), (255, 255, 255))

    def test_reject_labels_and_hash_mismatch(self):
        root, record, _, _ = next(inputs())
        process = Mock()
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            reader.measure((process, {}), {**record, "sha256": "0" * 64}, root)
        record["words"][-1]["text"] = "annotation"
        with self.assertRaisesRegex(ValueError, "transcription"):
            reader.measure((process, {}), record, root)
        process.stdin.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
