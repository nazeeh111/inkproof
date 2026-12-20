"""Audit the pairing and compare the same positions under both crop rules."""

from __future__ import annotations

from collections import Counter
from math import ceil

from .metrics import PRIMARY, ordered
from .predict import require


def validate_mapping(line, formula, mapping, *, count=3360, scans=37):
    require(len(line) == len(formula) == len(mapping) == count, "Wrong number of positions")
    require(
        len({r["id"] for r in mapping})
        == len({r["primary_id"] for r in mapping})
        == len({r["key"] for r in mapping})
        == count,
        "Pairing is not bijective",
    )
    require(set(line).isdisjoint(formula), "The panels share IDs")
    require(len({r["scan"] for r in line.values()}) == scans, "Wrong scan count")
    pairs = {}
    for item in mapping:
        k, t = item["id"], item["primary_id"]
        require(k in line and t in formula, "Unknown paired ID")
        a, b = line[k], formula[t]
        require(
            all(a[z] == item[z] for z in ("id", "key", "primary_id", "box", "inner", "extended")),
            "The Line key differs from the assignment",
        )
        require(b["id"] == t and a["primary_box"] == b["box"], "Wrong original box")
        require(
            all(
                a[z] == b[z]
                for z in (
                    "scan",
                    "key",
                    "table",
                    "cell",
                    "xml_id",
                    "line_extrema",
                    "cell_extrema",
                    "scan_sha256",
                    "page_sha256",
                    "label",
                )
            ),
            "Two different positions or references were paired",
        )
        x, _, r, _ = a["line_extrema"]
        _, y, _, bottom = b["box"]
        require(a["box"] == [x, y, r + 1, bottom], "Unexpected line span")
        pairs[k] = t
    return pairs


def transitions(rows, pairs):
    """Counts read from Line to Formula, preserving each scan and original ID."""
    line, formula = rows["line"], rows["formula"]
    table = {r["id"]: r for r in formula}
    votes = {}
    comparisons = {}
    for key in (PRIMARY, "mean", "weakest", "literal", "substring_best"):
        votes[key] = [
            {r["id"] for r in ordered(arm, key)[: ceil(len(arm) / 10)]} for arm in [line, formula]
        ]
        comparisons[key] = Counter()
    shifts = Counter()
    scans = {}
    for a in line:
        k = a["id"]
        b = table[pairs[k]]
        require(a["label"] == b["label"] and a["scan"] == b["scan"], "Wrong counterpart")
        kind = "_to_".join("wrong" if row["wrong"] else "right" for row in (a, b))
        shifts[kind] += 1
        scans.setdefault(a["scan"], Counter())[kind] += 1
        for key, (aa, bb) in votes.items():
            left = k in aa
            right = b["id"] in bb
            first = int(a["wrong"] and left)
            second = int(b["wrong"] and right)
            comparisons[key].update(
                reviewed_both=int(left and right),
                line_hits=first,
                formula_hits=second,
                both_hits=first * second,
                line_only_hit=first * (1 - second),
                formula_only_hit=second * (1 - first),
                delta=second - first,
            )
    return dict(
        n=len(line),
        direction="line_to_formula",
        correctness=shifts,
        by_scan=scans,
        review=ceil(len(line) / 10),
        queues=comparisons,
    )
