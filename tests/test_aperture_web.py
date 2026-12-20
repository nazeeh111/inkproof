"""Check the browser's complete edge reports and disclosures against Python."""

import base64
import json
import shutil
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from random import Random

from PIL import Image

from inkproof.aperture import aperture_test
from inkproof.aperture_proof import disclose_aperture
from tools.check_aperture import check

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/inkproof/web/aperture.js"
HARNESS = Path(__file__).with_name("aperture_parity.cjs")
DATA = ROOT / "benchmarks/results/attribution/context"
MANIFEST = "934ddca7151c4c789e82a9ce5b3c4fc4fd1376bf84340eccbb8bd656bb2e026b"
NODE = shutil.which("node")


def real_cases():
    raw = (DATA / "coordinates.jsonl").read_bytes()
    if sha256(raw).hexdigest() != MANIFEST:
        raise ValueError("Different development roster")
    for field in map(json.loads, raw.splitlines()):
        path = DATA / "images" / (field["id"] + ".png")
        if sha256(path.read_bytes()).hexdigest() != field["sha256"]:
            raise ValueError("Context changed")
        with Image.open(path) as im:
            if im.mode != "L":
                raise ValueError("Expected unscaled grayscale")
            yield field["id"], im.tobytes(), im.width, field["inner"], {}


def controls():
    def cropped(h, w, left, right):
        return bytes(
            0
            if y >= h // 5
            and y < h - h // 5
            and (left - 4 <= x < left + 5 or right - 4 <= x < right + 4)
            else 255
            for y in range(h)
            for x in range(w)
        )

    for height, width, a, b in [
        (1, 1, 0, 1),
        (7, 29, 3, 23),
        (20, 40, 16, 19),
        (20, 60, 0, 60),
        (20, 60, 10, 60),
        (20, 60, 0, 50),
        (20, 60, 10, 50),
        (21, 61, 10, 51),
        (32, 64, 16, 32),
    ]:
        yield f"shape-{height}-{a}-{b}", cropped(height, width, a, b), width, [a, 0, b, height], {}
    for value in (0, 31, 32, 255):
        yield f"contrast-{value}", bytes([0, value]) * 256, 32, [8, 0, 24, 16], {}
    # Equal minima, a collision bound and a remaining one-sample gap.
    for n, rows in enumerate(
        (
            (
                "10001111",
                "10110011",
                "00000100",
                "01000100",
                "00000100",
                "10000100",
                "10001010",
                "00111001",
            ),
            (
                "01010010",
                "00010000",
                "00001100",
                "10001000",
                "00000100",
                "00110011",
                "10000000",
                "00110010",
            ),
        )
    ):
        pixels = bytes(0 if v == "1" else 255 for row in rows for v in row)
        for a in (0, 4):
            yield f"caps-{n}-{a}", pixels, 8, [a, 0, a + 4, 8], {"levels": [0, 255], "allowance": 2}

    rng = Random(345391)
    for i in range(64):
        h = rng.randrange(8, 58)
        w = 3 * h
        inner = [h, 0, 2 * h, h]
        pixels = bytes(
            242 if y < h // 6 or y >= h - h // 6 else rng.choice((22, 22, 120, 215, 241, 247))
            for y in range(h)
            for _ in range(w)
        )
        yield f"ternary-{i}", pixels, w, inner, {"levels": [22, 215], "allowance": i % (h // 5 + 1)}


@unittest.skipUnless(NODE, "Browser parity needs Node.js with Web Crypto")
class TestBrowserAperture(unittest.TestCase):
    def compare_cases(self, cases):
        batch = [
            {
                "gray": base64.b64encode(gray).decode("ascii"),
                "width": w,
                "inner": inner,
                "options": opts,
            }
            for _, gray, w, inner, opts in cases
        ]
        child = subprocess.run(
            [NODE, str(HARNESS), str(SCRIPT)],
            input=json.dumps(batch),
            text=True,
            capture_output=True,
            timeout=240,
            check=False,
        )
        self.assertEqual(child.returncode, 0, child.stderr)
        results = json.loads(child.stdout)
        self.assertEqual(len(results), len(cases))
        for (name, pixels, w, inner, opts), record in zip(cases, results, strict=True):
            with self.subTest(field=name):
                expected = aperture_test(pixels, inner, width=w, **opts)
                del expected["sha256"]
                self.assertEqual(record["report"], expected)
                proofs = {
                    side: disclose_aperture(pixels, inner, side, width=w, **opts)
                    for side, e in expected["edges"].items()
                    if e and e["distance"] > expected["allowance"]
                }
                self.assertEqual(record["proofs"], proofs)
                for proof in record["proofs"].values():
                    validated = check(proof, pixels)
                    self.assertIs(validated["minimum_proved"], proof["minimum_proved"])
        return results

    def test_gazette(self):
        results = self.compare_cases(list(real_cases()))
        self.assertEqual(len(results), 600)
        self.assertEqual(sum(r["report"]["status"] == "inspect" for r in results), 12)
        self.assertEqual(sum(len(r["proofs"]) for r in results), 14)

    def test_controls(self):
        results = self.compare_cases(list(controls()))
        flags = {p["minimum_proved"] for r in results for p in r["proofs"].values()}
        self.assertEqual(flags, {False, True})
        self.assertEqual(
            {r["report"]["status"] for r in results}, {"inspect", "insufficient", "no_signal"}
        )


if __name__ == "__main__":
    unittest.main()
