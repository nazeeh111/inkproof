"""Check sparse-evidence arithmetic against exhaustive tiny image search."""

import copy
import json
import unittest
from base64 import b64decode, b64encode
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from random import Random

import cv2
import numpy as np
from PIL import Image

from benchmarks.trials import controlled, read_corpus
from inkproof import atlas, page_glyph
from inkproof.comparison import Pair, compare
from inkproof.numeric import raster
from inkproof.opening import _solve, cut, opening_certificate
from inkproof.segments import segment
from inkproof.witness import make_witness
from tools.check_opening import check

from .check_disclosure import verify
from .evidence import _extract, distinct, minimize, strip
from .study import positions

ROOT = Path(__file__).resolve().parent


def setUpModule():
    old = cv2.getNumThreads()
    unittest.addModuleCleanup(cv2.setNumThreads, old)
    cv2.setNumThreads(1)


def can_escape(starts, unblocked, width, height):
    pending = list(starts)
    seen = set(starts)
    while pending:
        i = pending.pop()
        y, x = divmod(i, width)
        if x in (0, width - 1) or y in (0, height - 1):
            return True
        for j in (i - 1, i + 1, i - width, i + width):
            if j in unblocked and j not in seen:
                pending.append(j)
                seen.add(j)
    return False


def brute(starts, visible, k, w, h):
    # Try every disclosure of genuine source paper and every smaller repair.
    # Setting every omitted nonseed to ink is the most favorable completion for A.
    for n in range(k, len(visible) + 1):
        for group in combinations(sorted(visible - starts), n):
            if all(
                can_escape(starts, set(group) - set(c), w, h) for c in combinations(group, k - 1)
            ):
                return n
    return None


class Disclosures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / "disclosure.json").read_text())
        cls.o = json.loads(Path("src/inkproof/demo/opening.json").read_bytes())
        cls.comp = json.loads(Path("examples/wells/comparison.json").read_bytes())
        with Image.open("benchmarks/engineering/images/wsp887-144.png") as image:
            cls.crop = image.convert("L").crop(cls.o["box"]).tobytes()

    def test_original(self):
        self.assertEqual(minimize(self.o), self.d)
        self.assertEqual(
            verify(self.d), dict(edit_lower_bound=6, disclosed_samples=45, minimum_checked=False)
        )
        self.assertEqual(
            verify(self.d, crop=self.crop, opening=self.o),
            dict(
                edit_lower_bound=6,
                disclosed_samples=45,
                minimum_checked=True,
                shortest_price=9,
                total_surcharge=9,
            ),
        )

    def test_rectangle(self):
        proof, stats = strip(self.o)
        self.assertEqual(check(proof, crop=self.crop)["k"], 6)
        self.assertEqual(proof["cut"], [[1776, y] for y in (1628, 1629, 1630, 1633, 1634, 1635)])
        self.assertEqual(distinct(self.o, self.d)["nonseed_samples"], 46)
        self.assertEqual(stats["rectangle"], [1776, 1628, 1777, 1636])
        self.assertEqual(stats["minimum_area"], 8)
        self.assertEqual(stats["minimum_square_side"], 8)

    def test_false_claims(self):
        for keys, value in (
            (("prices", 0, 2), 3),
            (("prices", 0, 2), -1),
            (("paths", 0, 1), self.d["paths"][1][1]),
            (("samples",), b64encode(bytes(45)).decode()),
            (("thresholds",), [115, 153]),
            (("k",), True),
        ):
            with self.subTest(keys=keys):
                d = copy.deepcopy(self.d)
                obj = d
                for key in keys[:-1]:
                    obj = obj[key]
                obj[keys[-1]] = value
                with self.assertRaises(ValueError):
                    verify(d, crop=self.crop, opening=self.o)
        with self.assertRaises(ValueError):
            verify(self.d, crop=bytes(400))

    def test_exhaustive(self):
        rng = Random(52927)
        w, h = 4, 4
        for _ in range(35):
            seeds = {5, 10} if rng.randrange(2) else {5}
            visible = seeds | set(rng.sample(range(w * h), rng.randrange(2, 10)))
            raw = bytes(255 if i in visible else 0 for i in range(w * h))
            base = dict(
                source=b64encode(raw).decode(),
                box=[0, 0, w, h],
                glyphs=["8", "3"],
                labels=["8", "3"],
                dark=0,
                paper=255,
                source_sha256=sha256(raw).hexdigest(),
                thresholds=[115, 140],
                seeds=[[j % w, j // w] for j in seeds],
            )
            for k in (1, 2, 3):
                optimum = brute(seeds, visible, k, w, h)
                if optimum is None:
                    with self.assertRaises(ValueError):
                        _extract(base, k)
                else:
                    result = verify(_extract(base, k), crop=raw)
                    self.assertEqual(result["disclosed_samples"], optimum)

    def test_real_interventions(self):
        check(self.o, comparison=self.comp, crop=self.crop)
        witness = self.comp["witness"]
        x, y, r, b = witness["box"]
        src, first, second = [
            np.frombuffer(b64decode(v), np.uint8).reshape(b - y, r - x).copy()
            for v in witness["planes"]
        ]
        # Keep registration and photometry fixed, change only the measured source.
        for n in range(7):
            if n:
                u, v = self.o["cut"][n - 1]
                src[v - y, u - x] = 0
            w = make_witness(src, first, second, box=witness["box"], labels=witness["labels"])
            changed = {**self.comp, "witness": w}
            receipt = opening_certificate(changed)
            self.assertEqual(check(receipt, comparison=changed)["k"], 6 - n)

    def test_single_seed(self):
        paper = np.ones((5, 5), bool)
        seed = np.zeros_like(paper)
        seed[2, 2] = True
        self.assertEqual(cut(paper, seed), 4)
        self.assertEqual(_solve(paper, seed, distinct=True), 1)


class Registration(unittest.TestCase):
    @staticmethod
    def fitted_page(page, catalog, key, *, table):
        with Image.open(catalog.parent / page["image"]) as image:
            gray = np.asarray(image.convert("L"))
        fields = []
        for row in controlled(page):
            x, y, r, b = row["box"]
            item = atlas.Field(1, row["id"], (x, y, r, b), segment(gray[y:b, x:r]))
            if 0 < len(item.strip.marks) <= 128:
                fields.append(item)
        atlas.fit(fields)
        if table:
            page_glyph.supplement(fields)
        return gray, next(f for f in fields if f.key == key)

    def test_neighboring_ink(self):
        cases = {
            "cord-test-085": ("l032w00", [(2, False), (3, False), (4, False)]),
            "cord-test-035": ("l014w01", [(1, True)]),
        }
        catalog = Path("benchmarks/receipts/pages.jsonl")
        for page in read_corpus(catalog):
            if page["id"] not in cases:
                continue
            key, expected = cases.pop(page["id"])
            gray, f = self.fitted_page(page, catalog, key, table=False)
            text = next(w["text"] for w in page["words"] if w["id"] == key)
            seen = [
                (i, complete)
                for i, _, rules, complete, _ in positions(f, gray, {"clean": text})
                if "shared" in rules[text[i]]
            ]
            self.assertEqual(seen, expected)
        self.assertFalse(cases)

    def test_adverse_examples(self):
        # Independent fitting uses all eligible boxes in each selected page.
        # A damaged 8 can have k=6, and an open 4 can fool a looser height gate.
        cases = {
            "wsp887-120": ("wsp887-120-r15c05", 1, "89", (6, 0, 13), {"cut"}),
            "wsp887-144": (
                "wsp887-144-r14c04",
                2,
                "83",
                (6, 3, 39),
                {"cut", "shared", "ninth", "two_exits", "two_shared", "spanning", "no_blank_row"},
            ),
            "tn2474-36": ("tn2474-36-r21c02", 3, "46", (4, 3, 1), {"ninth"}),
        }
        catalog = Path("benchmarks/engineering/pages.jsonl")
        for page in read_corpus(catalog):
            if page["id"] not in cases:
                continue
            key, i, pair, expected_counts, expected = cases.pop(page["id"])
            gray, field = self.fitted_page(page, catalog, key, table=True)
            _, got, by_digit, _, _ = next(v for v in positions(field, gray, {}) if v[0] == i)
            self.assertEqual(got, pair)
            self.assertEqual(by_digit[pair[0]] - {"paired_holes"}, expected)
            # Use the reference only as surrounding text after label-free fitting.
            word = next(w["text"] for w in page["words"] if w["id"] == key)
            a, beta = [word[:i] + letter + word[i + 1 :] for letter in got]
            left, aa = raster(field, a, trace=True)
            right, bb = raster(field, beta, trace=True)
            models = dict(
                paper=field.strip.paper,
                dark=field.strip.dark,
                a=[x for x in aa if x["slot"] == i],
                b=[x for x in bb if x["slot"] == i],
            )
            x, y, r, b = field.box
            comp = compare(
                gray[y:b, x:r], field.box, Pair(a, beta, left, right, models), field.strip.paper
            )
            record = opening_certificate(comp, page=gray)
            info = check(record, comparison=comp)
            self.assertEqual((info["k"], info["shared_k"], info["seed_count"]), expected_counts)
        self.assertFalse(cases)


if __name__ == "__main__":
    unittest.main()
