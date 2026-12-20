"""Direct enumeration and adversarial checks for minimum run disclosures."""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
import unittest
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

import numpy as np

from inkproof.runs import force_runs

CHECKER = Path(__file__).resolve().parents[1] / "tools" / "check_runs.py"
verify = runpy.run_path(str(CHECKER))["verify"]


def _crop(columns, height=2):
    """Positive counts give ink sites. -1 gives paper and zero gives an unknown column."""
    crop = np.full((height, len(columns)), 128, dtype=np.uint8)
    for x, value in enumerate(columns):
        if value == -1:
            crop[:, x] = 176
        elif value:
            crop[:value, x] = 80
    return crop


def _exhaust(height, width, max_budget):
    """Compare every source to all binary images and all disclosure subsets."""
    size = height * width
    masks = []
    for mask in range(1 << size):
        previous = runs = 0
        for x in range(width):
            on = any(mask & (1 << (y * width + x)) for y in range(height))
            runs += on and not previous
            previous = on
        masks.append((mask, runs))

    max_runs = (width + 1) // 2
    queries = list(product(range(1, max_runs + 2), range(max_budget + 1)))
    minima = {query: {} for query in queries}
    counts = dict.fromkeys(queries, 0)
    # Erasing any known pixel maps to an earlier source in this order.
    weights = [3 ** (size - 1 - i) for i in range(size)]
    for index, cells in enumerate(product(range(3), repeat=size)):
        if width >= 5 and index and index % 10000 == 0:
            print(f"{index} of {3**size} sources checked", file=sys.stderr, flush=True)
        certain = sum(1 << i for i, v in enumerate(cells) if v)
        ink = sum(1 << i for i, v in enumerate(cells) if v == 1)
        paper = sum(all(v == 2 for v in cells[x::width]) for x in range(width))
        distance = [size + 1] * (max_runs + 1)
        for mask, runs in masks:
            cost = ((ink ^ mask) & certain).bit_count()
            if cost < distance[runs]:
                distance[runs] = cost
        for i in range(1, len(distance)):
            distance[i] = min(distance[i], distance[i - 1])

        raw = bytes((128, 80, 176)[v] for v in cells)
        crop = np.frombuffer(raw, dtype=np.uint8).reshape(height, width)
        children = [index - v * weights[i] for i, v in enumerate(cells) if v]
        full = certain.bit_count(), ink.bit_count(), paper
        for query in queries:
            runs, budget = query
            expected = None, None, None
            if distance[runs - 1] > budget:
                # Minimize each of total pixels, ink sites and paper columns
                # independently, including disclosures with partial paper.
                table = minima[query]
                options = [full, *(table[child] for child in children if child in table)]
                expected = tuple(map(min, zip(*options, strict=True)))
                table[index] = expected
                counts[query] += 1
            result = force_runs(crop, runs, budget=budget)
            actual = result["observations"], result["ink_count"], result["paper_count"]
            if actual != expected:
                raise AssertionError((cells, query, expected, result))
            verify(result, raw)
    return counts


class RunTests(unittest.TestCase):
    def test_every_two_by_three_raster(self):
        counts = _exhaust(2, 3, 2)
        self.assertEqual(counts[1, 0], 3**6 - 2**6)
        self.assertEqual(counts[2, 0], 25)
        self.assertEqual(counts[2, 1], 0)
        self.assertEqual(counts[3, 0], 0)

    def test_more_islands_can_cost_less(self):
        for height in (1, 2, 128):
            crop = _crop([1, -1, 1, -1, 1], height)
            result = force_runs(crop, 2)
            self.assertEqual(result["observations"], 2 * height + 3)
            self.assertEqual(result["capacity"], 1)
            verify(result, crop.tobytes())

    def test_indeterminate_column_is_free_to_bridge(self):
        crop = _crop([1, -1, 1])
        crop[1, 1] = 175
        result = force_runs(crop, 2, budget=0)
        self.assertEqual(result["counterexample"], {"spans": [[0, 3]], "distance": 0})
        verify(result, crop.tobytes())

    def test_tied_merges_stop_at_the_requested_count(self):
        crop = _crop([2, -1, -1] * 3 + [2])
        result = force_runs(crop, 3, budget=4)
        rival = result["counterexample"]
        self.assertEqual((len(rival["spans"]), rival["distance"]), (2, 4))
        verify(result, crop.tobytes())

    def test_first_and_last_islands_are_eligible(self):
        # Endpoint example in Bengtsson and Chen (2006), Section 2.
        crop = _crop([2] + [-1] * 5 + [8, -1, 4] + [-1] * 7 + [6], height=8)
        for view in (crop, crop[:, ::-1]):
            proof = force_runs(view, 3, budget=2)
            self.assertEqual((proof["capacity"], proof["observations"]), (2, 47))
            verify(proof, view.tobytes())
            failure = force_runs(view, 3, budget=3)
            self.assertEqual(failure["counterexample"]["distance"], 3)
            verify(failure, view.tobytes())

    def test_all_capacities_at_field_size(self):
        for budget in range(5):
            need, bound = budget + 1, 10
            for s in range(1, need + 1):
                groups, tail = divmod(need, s)
                cols = [s] + ([-1] * s + [s]) * (bound + groups - 1)
                if tail:
                    cols.extend([-1] * tail + [tail])
                crop = _crop(cols + [0] * (256 - len(cols)), height=128)
                for view in (crop, crop[::-1, ::-1]):
                    result = force_runs(view, bound + 1, budget=budget)
                    self.assertEqual(result["capacity"], s)
                    self.assertEqual(result["ink_count"], need + bound * s)
                    self.assertEqual(result["paper_count"], need + (bound - 1) * s)
                    verify(result, view.tobytes())
                    failure = force_runs(view, bound + 1, budget=budget + 1)
                    self.assertEqual(failure["status"], "insufficient")
                    verify(failure, view.tobytes())

    def test_minimum_union_of_alternating_copies(self):
        # Enumerate copies directly. Two copies may reuse a source index
        # in different roles. Only reuse in the same role is forbidden.
        for word, runs, need in (
            ("101010101", 3, 3),
            ("11001101", 2, 3),
            ("1100110011", 3, 2),
            ("1110010111", 2, 3),
            ("11011011", 3, 2),
        ):
            target = "10" * (runs - 1) + "1"
            copies = [
                indices
                for indices in combinations(range(len(word)), len(target))
                if "".join(word[i] for i in indices) == target
            ]
            costs = []
            for family in combinations(copies, need):
                if all(len(set(role)) == need for role in zip(*family, strict=True)):
                    used = set().union(*family)
                    costs.append(sum(1 if word[i] == "1" else 3 for i in used))
            crop = _crop([1 if token == "1" else -1 for token in word], height=3)
            result = force_runs(crop, runs, budget=need - 1)
            self.assertEqual(result["observations"], min(costs, default=None))
            verify(result, crop.tobytes())

    def test_thresholds_and_large_requests(self):
        crop = np.array([[17, 19, 18, 17]], dtype=np.uint8)
        for runs in (1, 2, 3, 10**6):
            for budget in (0, 1, 10**6):
                options = dict(budget=budget, levels=[17, 19])
                result = force_runs(crop, runs, **options)
                verify(result, crop.tobytes())
                brief = force_runs(crop, runs, detail=False, **options)
                extra = {"source", "ink", "barriers", "lower_bound", "counterexample"}
                self.assertEqual(brief, {k: v for k, v in result.items() if k not in extra})
                with self.assertRaises(ValueError):
                    verify(brief)

    def test_receipt_tampering(self):
        crop = _crop([3, -1, -1, 3], height=3)
        good = force_runs(crop, 2)
        self.assertEqual(good["observations"], 10)
        verify(good)
        other = deepcopy(good)
        other["ink"][0] = [0, 2]
        verify(other)
        with self.assertRaises(ValueError):
            verify(good, crop.tobytes() + b"x")
        for field, value in (
            ("status", "insufficient"),
            ("budget", True),
            ("source", ""),
            ("sha256", "0" * 64),
            ("observations", 9),
            ("barriers", [1, 1]),
            ("barriers", [1, 3]),
            ("ink", [[0, 0], [0, 0], [3, 0], [3, 1]]),
            ("ink", [[0, 0], [0, 1], [0, 2], [3, 1]]),
            ("lower_bound", {"spans": [[0, 2], [3, 4]], "distance": 1}),
            ("lower_bound", {"spans": [[0, 1], [1, 4]], "distance": 2}),
            ("lower_bound", {"spans": [[0, 1], [3, 4]], "distance": False}),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                verify(dict(good, **{field: value}))
        bad = force_runs(crop, 3)
        verify(bad)
        bad["counterexample"] = {"spans": [], "distance": 6}
        with self.assertRaises(ValueError):
            verify(bad)

    def test_checker_runs_without_site_packages(self):
        crop = _crop([2, -1, -1, 2])
        data = json.dumps(force_runs(crop, 2))
        command = [sys.executable, "-I", "-S", str(CHECKER), "-"]
        out = subprocess.run(command, input=data.encode(), check=True, capture_output=True)
        self.assertEqual(json.loads(out.stdout)["observations"], 8)
        duplicate = '{"budget": 1, ' + data[1:]
        out = subprocess.run(command, input=duplicate.encode(), check=False, capture_output=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn(b"Duplicate JSON key", out.stderr)

    def test_validation(self):
        crop = _crop([1])
        for invalid in (
            [],
            np.ma.masked_array(crop, mask=True),
            crop.astype(float),
            crop[:, :0],
            crop[0],
            _crop([0] * 16385),
        ):
            with self.assertRaises(ValueError):
                force_runs(invalid, 1)
        for runs in (0, -1, 1.0, True):
            with self.assertRaises(ValueError):
                force_runs(crop, runs)
        for options in (
            dict(budget=-1),
            dict(budget=False),
            dict(detail=1),
            dict(levels=[0, 0]),
            dict(levels=[0, 256]),
            dict(levels=[0, False]),
            dict(levels=None),
        ):
            with self.assertRaises(ValueError):
                force_runs(crop, 1, **options)


if __name__ == "__main__":
    if sys.argv[1:] == ["--exhaustive"]:
        for (r, k), finite in _exhaust(2, 5, 4).items():
            print(f"runs={r} budget={k} forced={finite} insufficient={3**10 - finite}")
    else:
        unittest.main()
