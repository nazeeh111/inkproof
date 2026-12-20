"""Tie-aware ranking, selective review and calibration for the aperture panels."""

from __future__ import annotations

from collections import Counter
from itertools import groupby
from math import ceil, fsum, log

import numpy as np

PRIMARY = "priority"
COMPARISONS = (
    "mean",
    "weakest",
    "literal",
    "literal_best",
    "window_best",
    "substring_best",
    "substring_paper",
    "substring_two",
    "substring_one_side",
    "combined",
)
CALIBRATED = (
    "mean",
    "weakest",
    "literal",
    "literal_best",
    "window_best",
    "substring_best",
    "priority",
)
BUDGETS = (1, 2, 5, 10, 20)
GROUPS = 4000
SEED = 81927


def ratio(x, n):
    return x / n if n else None


def rounded(x):
    if isinstance(x, dict):
        return {str(k): rounded(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return [rounded(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 10)
    if isinstance(x, np.integer):
        return int(x)
    return x


def ordered(records, method):
    return sorted(records, key=lambda r: (-r["scores"][method], r["id"]))


def rank(records, method, event="wrong"):
    """Non-interpolated AP. One threshold per distinct score, including ties."""
    rows = ordered(records, method)
    positives = sum(r[event] for r in rows)
    n = tp = 0
    parts = []
    limits = {j: ceil(j * len(rows) / 100) for j in BUDGETS}
    seen = {}
    needed = {}
    for _, items in groupby(rows, key=lambda r: r["scores"][method]):
        group = list(items)
        total = len(group)
        found = sum(r[event] for r in group)
        for r in (50, 80, 90):
            if positives and r not in needed and 100 * (tp + found) >= r * positives:
                needed[r] = n + total
        for j, k in limits.items():
            if n < k <= n + total:
                actual = tp + sum(r[event] for r in group[: k - n])
                expected = tp + found * (k - n) / total
                seen[j] = dict(
                    review=k,
                    caught=actual,
                    precision=actual / k,
                    recall=ratio(actual, positives),
                    expected=expected,
                    least=tp + max(0, found - total + k - n),
                    most=tp + min(found, k - n),
                )
        n += total
        tp += found
        if found:
            parts.append(found * tp / n)
    return dict(ap=ratio(fsum(parts), positives), positive=positives, review=seen, to_recall=needed)


def calibration_fit(rows, name):
    """Ten approximate equal-count bins on development, never splitting a tie.

    Add a half-count to each class per bin, then pool neighboring bins
    into a nondecreasing risk curve. Preserve the exact integer sufficient
    statistics. No calibration step changes the ranking.
    """
    blocks = []
    n = 0
    for score, g in groupby(reversed(ordered(rows, name)), key=lambda x: x["scores"][name]):
        chunk = list(g)
        # Put every tied cut in the earlier interval.
        j = n * 10 // len(rows)
        if not blocks or blocks[-1][0] != j:
            blocks.append([j, 0, 0, 0])
        blocks[-1][1] = score
        blocks[-1][2] += len(chunk)
        blocks[-1][3] += sum(r["wrong"] for r in chunk)
        n += len(chunk)
    stack = []
    for _, end, count, err in blocks:
        stack.append(dict(upper=end, num=2 * err + 1, den=2 * count + 2))
        while len(stack) > 1:
            a, b = stack[-2:]
            if a["num"] * b["den"] <= b["num"] * a["den"]:
                break
            stack[-2:] = [dict(upper=b["upper"], num=a["num"] + b["num"], den=a["den"] + b["den"])]
    # Extrapolate the final pooled risk to larger scores.
    stack[-1]["upper"] = 1.0
    return stack


def apply_curve(x, curve):
    for b in curve:
        if x <= b["upper"]:
            return b["num"] / b["den"]
    raise ValueError("Risk score must be in [0,1]")


def calibration(rows, name, curve=None):
    raw = [r["scores"][name] for r in rows]
    p = [apply_curve(x, curve) for x in raw] if curve else raw
    if not all(0 <= x <= 1 for x in p):
        raise ValueError("Invalid prediction")
    truth = [r["wrong"] for r in rows]
    bins = []
    for i in range(10):
        indices = [j for j, q in enumerate(p) if min(9, int(10 * q)) == i]
        n = len(indices)
        bins.append(
            dict(
                bin=i, n=n, wrong=sum(truth[j] for j in indices), total=fsum(p[j] for j in indices)
            )
        )
    n = len(p)
    brier = fsum((a - y) ** 2 for a, y in zip(p, truth, strict=True)) / n
    ece = fsum(abs(b["wrong"] - b["total"]) for b in bins) / n
    nll = -fsum(log(max(1e-12, a if y else 1 - a)) for a, y in zip(p, truth, strict=True)) / n
    cuts = {}
    for fence in (0.005, 0.01, 0.02, 0.05):
        selected = [y for a, y in zip(p, truth, strict=True) if a <= fence]
        count = len(selected)
        cuts[str(fence)] = dict(
            n=count,
            wrong=sum(selected),
            coverage=count / n,
            accuracy=ratio(count - sum(selected), count),
        )
    return dict(brier=brier, ece=ece, nll=nll, bins=bins, selective=cuts)


def ap_by_scan(rows, name, scans, weights):
    """Apply the same whole-scan multiplicities to every candidate ranking."""
    args = ordered(rows, name)
    idx = np.array([scans[r["scan"]] for r in args], dtype=np.int32)
    y = np.array([int(r["wrong"]) for r in args], dtype=np.int32)
    keys = np.array([r["scores"][name] for r in args], dtype=np.float64)
    group = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    out = []
    for begin in range(0, len(weights), 48):
        factors = weights[begin : begin + 48, idx]
        x = np.add.reduceat(factors * y, group, axis=1)
        n = np.cumsum(np.add.reduceat(factors, group, axis=1), axis=1)
        total = np.cumsum(x, axis=1)
        prec = total / np.maximum(1, n)
        mass = (prec * x).sum(axis=1)
        out.append(
            np.divide(mass, total[:, -1], out=np.full(len(mass), np.nan), where=total[:, -1] > 0)
        )
    return np.concatenate(out)


def sensitivity(rows, extra=(), *, draws=GROUPS):
    sizes = Counter(r["scan"] for r in rows)
    scan = {k: i for i, k in enumerate(sorted(sizes))}
    n = len(scan)
    rng = np.random.Generator(np.random.PCG64(SEED))
    sample = rng.integers(0, n, (draws, n))
    boot = np.array([np.bincount(x, minlength=n) for x in sample])
    weights = np.vstack(
        [np.ones((1, n), dtype=int), np.ones((n, n), dtype=int) - np.eye(n, dtype=int), boot]
    )

    def summarize(vals):
        result = dict(point=float(vals[0]) if np.isfinite(vals[0]) else None)
        for label, subset in [("omit", vals[1 : n + 1]), ("boot", vals[n + 1 :])]:
            subset = np.sort(subset[np.isfinite(subset)])
            k = len(subset)
            if not k:
                result[label] = dict(valid=0, low=None, high=None)
                continue
            i = 0 if label == "omit" else max(0, ceil(0.025 * k) - 1)
            result[label] = dict(valid=k, low=float(subset[i]), high=float(subset[k - 1 - i]))
        return result

    raw = {k: ap_by_scan(rows, k, scan, weights) for k in (PRIMARY, *COMPARISONS, *extra)}
    for k, value in raw.items():
        check = rank(rows, k)["ap"]
        if check is not None and abs(value[0] - check) > 1e-11:
            raise ArithmeticError("Weighted and unweighted AP disagree")
    base = np.maximum.reduce([raw[k] for k in ["mean", "weakest", "literal"]])
    delta = {k: summarize(raw[PRIMARY] - v) for k, v in raw.items() if k != PRIMARY}
    delta["best_original"] = summarize(raw[PRIMARY] - base)
    delta["ocr_context_only"] = summarize(raw["substring_best"] - raw["substring_paper"])
    return dict(
        scans=dict(sizes),
        seed=SEED,
        draws=draws,
        ap={k: summarize(v) for k, v in raw.items()},
        difference=delta,
    )


def decisions(rows):
    """Five simulated replacements. Record improvements and collateral damage."""
    options = {
        "white": lambda r: r["reads"]["paper"],
        "always_widen": lambda r: r["reads"]["wide"],
        "only_warning": lambda r: r["reads"]["wide"] if r["scores"]["warning"] else None,
        "repeatable_extension": lambda r: r["side"]["reading"] if r["side"] else None,
        "geometric_extension": lambda r: r["side"]["reading"] if r["scores"]["repeat"] else None,
    }
    out = {}
    for name, select in options.items():
        fixed = damaged = other = original = 0
        for r in rows:
            q = select(r)
            if not q or q == r["reads"]["original"]:
                continue
            fixed += q == r["label"]
            damaged += not r["wrong"]
            other += r["wrong"] and q != r["label"]
            original += r["wrong"]
        n = fixed + damaged + other
        out[name] = dict(
            changed=n,
            fixed=fixed,
            damaged=damaged,
            changed_wrong_to_other_wrong=other,
            wrong_proposals=damaged + other,
            precision=ratio(fixed, n),
            net=fixed - damaged,
        )
        if fixed + other != original:
            raise ArithmeticError("Correction accounting")
    return out
