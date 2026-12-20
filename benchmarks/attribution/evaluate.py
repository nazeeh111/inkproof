"""Score all disjoint Gazette fields, preserving the primary denominator."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np

from .predict import METHODS, ROOT, check, encode, sha

DATA = ROOT / "benchmarks/gazette-confirm"
RESULT = ROOT / "benchmarks/results/attribution"
PRED = "c3d25bd4870dee45c5b730da2da17e807b12eb34ce8631e048535bfa55777b72"
INPUT = "03eafd365459d8e8646507ca8a0161062895934096a023d249ff8bc24c8ec614"
KEY = "d57f9c206ef55388a524f39fb2d3f44217ff6f6e3eb6937a9109038b5105b1a9"
INVENTORY = "cbe7b51f136b2cd66cc852dc3969c29bb0851e63a2c51bdc64a55c3e47fcfbe6"
ALL = (*METHODS, "greedy", "conditional")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def lines(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def text_position(text, n):
    token = text.strip()
    # Match the previous Gazette study's precommitted treatment of
    # exterior whitespace and internal punctuation, but convert unmarked to -1.
    if re.fullmatch("[0-9]+", token) and len(token) == n:
        return -1
    m = re.fullmatch("([0-9]+)[.,·]([0-9]+)", token)
    return len(m[1]) if m and len(token) == n + 1 else None


def bind(geometry=None):
    check()
    seal = RESULT / "PREDICTIONS.sha256"
    manifest = DATA / "blind/inputs.jsonl"
    ref = DATA / "sealed/labels.jsonl"
    require(
        sha(seal) == PRED
        and sha(manifest) == INPUT
        and sha(ref) == KEY
        and sha(DATA / "INVENTORY.sha256") == INVENTORY,
        "Changed study commitments",
    )
    for line in seal.read_text().splitlines():
        pin, name = line.split("  ")
        require(sha(RESULT / name) == pin, "Changed " + name)
    labels = lines(ref)
    by_id = {r["id"]: r for r in labels}
    require(len(labels) == len(by_id) == 600, "Incomplete or duplicate labels")
    source = lines(manifest)
    geo = lines(RESULT / "geometry.jsonl")
    ctc = lines(RESULT / "ctc.jsonl")
    if geometry is not None:
        require(geo == lines(geometry), "Changed replay decision or diagnostic")
    result = []
    for item, g, c in zip(source, geo, ctc, strict=True):
        key = item["id"]
        r = by_id.pop(key)
        require(
            set(item) == {"id", "image", "n_digits"} and c["id"] == g["id"] == key,
            "Identifier mismatch",
        )
        require(
            r["image"] == item["image"] and set(g["pred"]) == set(METHODS), "Wrong crop or methods"
        )
        require(
            sha(manifest.parent / item["image"])
            == r["png_sha256"]
            == g["image_sha256"]
            == c["image_sha256"],
            "Pixels do not bind",
        )
        n = r["n_digits"]
        require(
            n == item["n_digits"] == g["n_digits"] == c["n_digits"]
            and g["size"] == [r["width"], r["height"]],
            "Inconsistent dimensions or digit count",
        )
        target = r["mark"] or -1
        require(
            text_position(r["label"], n) == target
            and r["digits"] == re.sub(r"[.,·]", "", r["label"]),
            "Incorrect target normalization",
        )
        require(
            Fraction(r["pi_num"], r["pi_den"]) * Fraction(r["weight_num"], r["weight_den"]) == 1
            and 0 < r["pi_num"] <= r["pi_den"],
            "Incorrect design weights",
        )
        pred = dict(
            **g["pred"],
            conditional=None if c["slot"] is None else (c["slot"] or -1),
            greedy=text_position(c["greedy"]["text"], n),
        )
        require(
            all(a is None or (type(a) is int and -1 <= a < n) for a in pred.values()),
            "Invalid predicted position",
        )
        require(
            pred["ownership"] in (None, pred["raw"]), "Promoted a withholding or changed position"
        )
        require(r["status"] == "sample" and not r["earlier_pixel_duplicate"], "Ineligible sample")
        result.append(
            dict(
                id=key,
                label=r["label"],
                target=target,
                n=n,
                scan=r["scan"],
                box=r["box"],
                screen=r["screen"],
                flags=r["flags"],
                symbol=r["symbol"],
                screened=r["screened"],
                stratum=r["stratum"],
                weight=[r["weight_num"], r["weight_den"]],
                pred=pred,
                observation=r["observation"],
                greedy=c["greedy"]["text"],
                reason=g.get("reason"),
                conditional_mass=c["top_mass"],
            )
        )
    require(not by_id, "Some references have no result")
    return result


def ratio(v, w):
    return v / w if w else None


def totals(rows, name, weighted):
    # Keep counts rational until the final division. The same rules work
    # for designs in which the two scan strata receive unequal weights.
    keys = "fields marked plain right right_marked right_plain wrong invented omitted misplaced leading withheld"
    c = Counter(dict.fromkeys(keys.split(), 0))
    for r in rows:
        q = Fraction(*r["weight"]) if weighted else 1
        y = r["target"]
        p = r["pred"][name]
        cls = "marked" if y >= 0 else "plain"
        c["fields"] += q
        c[cls] += q
        if p is None:
            c["withheld"] += q
        elif y == p:
            c["right"] += q
            c["right_" + cls] += q
        else:
            c["wrong"] += q
            c["invented" if y < 0 else "omitted" if p < 0 else "misplaced"] += q
            if p == 0:
                c["leading"] += q
    to_number = float if weighted else int
    num = {k: to_number(v) for k, v in c.items()}
    called = num["right"] + num["wrong"]
    return {
        **num,
        "accuracy": ratio(num["right"], num["fields"]),
        "coverage": ratio(called, num["fields"]),
        "selective": ratio(num["right"], called),
        "marked_accuracy": ratio(num["right_marked"], num["marked"]),
        "plain_accuracy": ratio(num["right_plain"], num["plain"]),
    }


def summarize(rows, weighted=False):
    methods = {name: totals(rows, name, weighted) for name in ALL}
    raw = methods["raw"]
    owner = methods["ownership"]
    v = methods["thin"]
    return dict(
        methods=methods,
        keep=ratio(owner["right"], raw["right"]),
        remove=ratio(raw["wrong"] - owner["wrong"], raw["wrong"]),
        gain=v["accuracy"] - methods["margin"]["accuracy"],
        gap_to_conditional={
            m: methods[m]["accuracy"] - methods["conditional"]["accuracy"]
            for m in ("raw", "ownership", "thin", "margin")
        },
    )


def gates(raw, weighted):
    def pass_rate(value, minimum):
        return value is not None and value >= minimum

    keep = {}
    thin = {}
    for group, r in (("raw", raw), ("weighted", weighted)):
        o = r["methods"]["ownership"]
        f = r["methods"]["thin"]
        keep[group] = dict(
            retention=pass_rate(r["keep"], 0.70),
            removal=pass_rate(r["remove"], 0.80),
            accuracy=pass_rate(o["selective"], 0.99),
            coverage=pass_rate(o["coverage"], 0.15),
        )
        thin[group] = dict(
            gain=pass_rate(r["gain"], 0.05),
            accuracy=pass_rate(f["accuracy"], 0.90),
            selective=pass_rate(f["selective"], 0.98),
            marked=pass_rate(f["marked_accuracy"], 0.8),
            plain=pass_rate(f["plain_accuracy"], 0.8),
        )
    a = raw["methods"]["ownership"]
    keep["counts"] = dict(marked=a["right_marked"] >= 10, plain=a["right_plain"] >= 10)
    enough = a["fields"] >= 300 and raw["methods"]["raw"]["wrong"] >= 10

    def verdict(groups):
        return "met" if all(all(o.values()) for o in groups.values()) else "missed"

    return dict(
        primary=verdict(keep) if enough else "unevaluable",
        heuristic=verdict(thin),
        primary_gates=keep,
        heuristic_gates=thin,
    )


def by(data, key):
    return {s: [r for r in data if key(r) == s] for s in sorted({key(r) for r in data})}


def uncertainty(data, weighted):
    # Resample whole scans with their realized sizes. Keep each observation's
    # original design weight in weighted replicates. This is a dependence
    # sensitivity analysis, distinct from design-based population intervals.
    clusters = by(data, lambda r: r["scan"])
    # A common multiplier cancels in every ratio, including differences
    # of proportions. Keep counts integral here so BLAS reduction order
    # cannot change the least significant bits. Population totals above
    # still retain all inverse sampling weights.
    constant = len({Fraction(*r["weight"]) for r in data}) == 1
    profiles = [summarize(g, weighted and not constant) for g in clusters.values()]
    n = len(clusters)
    draw = np.random.default_rng(5781).integers(n, size=(4000, n))
    W = np.stack([(draw == i).sum(1) for i in range(n)], axis=1)
    leave = np.ones((n, n), dtype=int) - np.eye(n, dtype=int)
    stacked = np.vstack((W, leave))

    def vector(key, name="raw"):
        return stacked @ np.array([p["methods"][name][key] for p in profiles])

    def divide(a, b):
        result = np.full(len(stacked), np.nan)
        return np.divide(a, b, where=b > 0, out=result)

    def summarize_draws(x):
        samples = x[: len(W)]
        valid = samples[np.isfinite(samples)]
        drop = x[len(W) :]
        use = drop[np.isfinite(drop)]
        return dict(
            valid=len(valid),
            percentile=np.quantile(valid, [0.025, 0.975]).tolist() if len(valid) else None,
            valid_omissions=len(use),
            range=[float(use.min()), float(use.max())] if len(use) else None,
            omit={
                k: float(v) if np.isfinite(v) else None for k, v in zip(clusters, drop, strict=True)
            },
        )

    den = vector("fields")
    out = {}
    for name in ALL:
        good = vector("right", name)
        chosen = good + vector("wrong", name)
        out[name] = dict(
            accuracy=summarize_draws(divide(good, den)),
            coverage=summarize_draws(divide(chosen, den)),
            selective=summarize_draws(divide(good, chosen)),
            marked=summarize_draws(divide(vector("right_marked", name), vector("marked"))),
            plain=summarize_draws(divide(vector("right_plain", name), vector("plain"))),
        )
    bad = vector("wrong")
    return dict(
        scans=n,
        methods=out,
        keep=summarize_draws(divide(vector("right", "ownership"), vector("right"))),
        remove=summarize_draws(divide(bad - vector("wrong", "ownership"), bad)),
        gain=summarize_draws(divide(vector("right", "thin") - vector("right", "margin"), den)),
        vs_pp={
            m: summarize_draws(divide(vector("right", m) - vector("right", "conditional"), den))
            for m in ("raw", "ownership", "thin", "margin")
        },
    )


def population_interval(N, n, x):
    """Equal-tailed 95% inversion for a binary trait under uniform sampling.

    Count subsets with integer arithmetic, including equality on each tail.
    Only for one covered stratum with a simple draw without replacement.
    """
    from math import comb

    if not 0 <= x <= n <= N:
        raise ValueError("Impossible population or sample count")
    total = comb(N, n)

    def low(at_least):
        lo, hi = at_least, N - n + at_least
        while lo < hi:
            K = (lo + hi) // 2
            count = 0
            a = comb(K, at_least) * comb(N - K, n - at_least)
            for i in range(at_least, min(n, K) + 1):
                count += a
                if 40 * count >= total:
                    break
                a = a * (K - i) * (n - i) // ((i + 1) * (N - K - n + i + 1))
            if 40 * count >= total:
                hi = K
            else:
                lo = K + 1
        return lo

    return [low(x), N - low(n - x)]


def analyze(data):
    raw = summarize(data)
    weighted = summarize(data, True)
    require(
        len({r["stratum"] for r in data}) == 1 and len({tuple(r["weight"]) for r in data}) == 1,
        "Finite-population intervals require one simple random sample",
    )
    n = len(data)
    N = Fraction(*data[0]["weight"]) * n
    require(N == 2273, "Invalid covered frame")
    design = {
        name: {
            k: population_interval(int(N), n, details[k]) for k in ("right", "wrong", "withheld")
        }
        for name, details in raw["methods"].items()
    }
    # Keep exact screen status separately from the presence of an
    # unmistakable border rule (r) and/or isolated edge fragment (e).
    groups = {}
    for name, fn in {
        "position": lambda r: r["target"],
        "n": lambda r: r["n"],
        "scan": lambda r: r["scan"],
        "screen": lambda r: r["screen"],
        "symbol": lambda r: r["symbol"] or "none",
        "boundary": lambda r: (
            ("r" if "r" in r["flags"] else "") + ("e" if "e" in r["flags"] else "") or "none"
        ),
    }.items():
        groups[name] = {str(key): summarize(group) for key, group in by(data, fn).items()}
    return dict(
        full=raw,
        weighted=weighted,
        verdict=gates(raw, weighted),
        screened=summarize([r for r in data if r["screened"]]),
        uncertainty=uncertainty(data, False),
        weighted_uncertainty=uncertainty(data, True),
        population=int(N),
        population_intervals=design,
        groups=groups,
    )


def publish(path, data):
    if path.exists():
        require(path.read_bytes() == data.encode(), "Result changed " + path.name)
    else:
        path.write_bytes(data.encode())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--geometry", type=Path, help="Check a complete fresh ledger")
    args = p.parse_args()
    fields = bind(args.geometry)
    summary = analyze(fields)
    publish(RESULT / "fields.jsonl", "".join(encode(r) + "\n" for r in fields))
    publish(
        RESULT / "metrics.json",
        json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
    )
    print(summary["verdict"])
    for name, r in summary["full"]["methods"].items():
        print(name, r["right"], r["wrong"], r["withheld"])
