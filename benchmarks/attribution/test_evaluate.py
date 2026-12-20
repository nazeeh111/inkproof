"""Check direction labels, full-denominator gates and design coverage."""

import unittest
from math import comb

from .evaluate import ALL, bind, gates, population_interval, summarize, text_position, uncertainty


class AuditTests(unittest.TestCase):
    def test_agreement_and_leading_slot(self):
        self.assertEqual(text_position(" 004 ", 3), -1)
        self.assertEqual(text_position("0,04", 3), 1)
        self.assertEqual(text_position("10·1", 3), 2)
        self.assertIsNone(text_position("·101", 3))
        self.assertIsNone(text_position("10.", 2))

        def row(y, x, weight):
            return dict(target=y, weight=[weight, 1], pred={k: x for k in ALL})

        sample = [row(-1, 0, 5), row(1, 0, 2), row(-1, None, 1), row(1, 1, 2)]
        m = summarize(sample, True)["methods"]["ownership"]
        self.assertEqual((m["right"], m["wrong"], m["withheld"]), (2, 7, 1))
        self.assertEqual((m["leading"], m["invented"], m["misplaced"]), (7, 5, 2))

    def test_validity_for_small_finite_populations(self):
        # For every possible number of affected fields, at least 95% of
        # equiprobable samples must keep that number inside the interval.
        for N in range(1, 14):
            for n in range(1, N + 1):
                bounds = [population_interval(N, n, x) for x in range(n + 1)]
                for K in range(N + 1):
                    keep = sum(
                        comb(K, x) * comb(N - K, n - x)
                        for x, (lo, hi) in enumerate(bounds)
                        if lo <= K <= hi
                    )
                    self.assertGreaterEqual(20 * keep, 19 * comb(N, n))

    def test_every_draw_counts(self):
        rows = bind()
        self.assertEqual(len(rows), 600)
        self.assertEqual(uncertainty(rows, True), uncertainty(rows, False))
        full = summarize(rows)
        weighted = summarize(rows, True)
        self.assertEqual(gates(full, weighted)["primary"], "missed")
        self.assertEqual(gates(full, weighted)["heuristic"], "missed")
        self.assertEqual(weighted["methods"]["ownership"]["fields"], 2273)
        for name in ALL:
            a, b = (s["methods"][name] for s in (full, weighted))
            self.assertEqual(a["right"] + a["wrong"] + a["withheld"], 600)
            for key in ("accuracy", "coverage", "selective"):
                self.assertAlmostEqual(a[key], b[key])
        # Post hoc screening changes the second verdict. It is not a
        # replacement for the probability draw defined in the plan.
        small = [r for r in rows if r["screened"]]
        self.assertEqual(len(small), 510)
        self.assertEqual(gates(summarize(small), summarize(small, True))["heuristic"], "met")
