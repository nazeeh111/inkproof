"""Post hoc script robustness comparison. No fitted cutoffs or glyph identities."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof.relative import script_position
from inkproof.trimmed import TRIMS, trimmed_position

from .analyze import bind, require

B = Path(__file__).resolve().parents[1]
SOURCE = B / "scripts-panel" / "sealed"
OUTPUT = B / "results" / "scripts"


def apply_edits(image, bounds):
    a = image.copy()
    for key in ("first", "second"):
        for x, y in bounds[key]["insert"]:
            a[y, x] = 0
        for x, y in bounds[key]["remove"]:
            a[y, x] = 255
    return a


def row_details(r):
    gray = np.asarray(Image.open(SOURCE / "images" / (r["id"] + ".png")).convert("L"))
    boxes = r["blind_boxes"]
    results = {}
    if boxes[0][2] > boxes[1][0]:
        raise ValueError("Need disjoint base and operand")
    # Recompute center-only baseline in integer arithmetic.
    nominal = trimmed_position(gray, *boxes, trim="raw", levels=(128, 128), budget=0)
    require(nominal["position"] == r["blind"]["midpoint"], "Nominal baseline mismatch")
    for k in (0, 1, 2, 4):
        if k == 2:
            results["order2"] = r["blind"]["order"]
        else:
            results["order" + str(k)] = script_position(gray, *boxes, budget=k, detail=False)[
                "position"
            ]
        for trim in TRIMS:
            ans = trimmed_position(gray, *boxes, trim=trim, budget=k, detail=False)
            results[trim + str(k)] = ans["position"]
    # Take a literal extreme against the baseline at threshold 128.
    # We do not know the best attack on any of the other comparators.
    challenger = trimmed_position(
        gray, *boxes, trim="raw", levels=(128, 128), budget=2, detail=False
    )
    changed = []
    if challenger["position"] is None:
        for margins in challenger["margins"].values():
            for witness in margins.values():
                altered = apply_edits(gray, witness)
                value = trimmed_position(altered, *boxes, trim="raw", levels=(128, 128), budget=0)[
                    "position"
                ]
                if value == nominal["position"]:
                    continue
                edits = sum(
                    len(witness[k][e]) for k in ("first", "second") for e in ("insert", "remove")
                )
                changed.append((edits, witness, altered, value))
    shifted = None
    if changed:
        _, event, altered, value = min(changed, key=lambda a: a[0])
        calls = {"raw": value}
        for rule in ("budget", "2pct"):
            # Evaluate this trim level at 128 on new pixels without
            # another edit allowance. Recount endpoints directly.
            centers = []
            for x, y, u, v in boxes:
                yy = np.nonzero(altered[y:v, x:u] <= 128)[0] + y
                trim = 2 if rule == "budget" else len(yy) // 50
                require(2 * trim < len(yy), "Undefined edited mark")
                centers.append((int(yy[trim]), int(yy[len(yy) - 1 - trim])))
            (a, b), (c, d) = centers
            delt = 25 * (a + b - c - d)
            lim = 9 * (b - a + 1)
            calls[rule] = "super" if delt >= lim else "sub" if delt <= -lim else "baseline"
        calls["order"] = script_position(
            altered, *boxes, levels=(128, 128), budget=0, detail=False
        )["position"]
        for name, val in calls.items():
            if results[name + "2"] is not None:
                require(results[name + "2"] == val, "A changed decision was certified")
        shifted = dict(witness=event, after=calls)
    return dict(
        id=r["id"],
        truth=r["position"],
        set=r["set"],
        arm=r["arm"],
        family=r["family"],
        nominal=nominal["position"],
        positions=results,
        baseline_extreme=shifted,
    )


def counts(rows):
    def summarize(pairs):
        d = Counter("abstain" if p is None else "correct" if p == a else "wrong" for a, p in pairs)
        return {k: d[k] for k in ("correct", "wrong", "abstain")}

    methods = sorted(rows[0]["positions"])
    examples = [r for r in rows if r["baseline_extreme"] is not None]
    return dict(
        n=len(rows),
        robust={k: summarize((r["truth"], r["positions"][k]) for r in rows) for k in methods},
        changed_by_extreme=len(examples),
        extreme={
            k: summarize((r["truth"], r["baseline_extreme"]["after"][k]) for r in examples)
            for k in ("raw", "2pct", "budget", "order")
        },
    )


if __name__ == "__main__":
    groups, powers = bind(SOURCE, OUTPUT)
    inputs = [r for g in groups for r in g] + powers
    ledger = []
    for i, r in enumerate(inputs):
        ledger.append(row_details(r))
        if i % 25 == 0:
            print(i + 1, len(inputs), flush=True)
    metrics = {k: counts([r for r in ledger if r["arm"] == k]) for k in ("matched", "power10")}
    for name, v in (
        (
            "extremes.jsonl",
            "".join(json.dumps(r, sort_keys=True, allow_nan=False) + "\n" for r in ledger),
        ),
        ("post-hoc.json", json.dumps(metrics, sort_keys=True, indent=2, allow_nan=False) + "\n"),
    ):
        path = OUTPUT / name
        if path.exists():
            require(path.read_bytes() == v.encode(), "Results changed " + name)
        else:
            path.write_text(v)
    for k, q in metrics.items():
        print(k, q["n"], q["changed_by_extreme"], q["extreme"])
