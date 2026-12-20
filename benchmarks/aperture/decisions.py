"""Implement the predeclared decisions. Use only on unopened panels after prediction lock."""

from __future__ import annotations

from collections import Counter
from math import ceil

from .metrics import PRIMARY, ordered, ratio


def meets(x, y):
    return x is not None and x >= y


def positive(x):
    return x is not None and x > 0


def queue_gain(methods):
    best = max(methods[k]["review"][10]["caught"] for k in ("mean", "weakest", "literal"))
    proposed = methods[PRIMARY]["review"][10]["caught"]
    return dict(proposed=proposed, best_original=best, gain=proposed - best)


def decide(rows, summary):
    ranking = summary["methods"][PRIMARY]
    delta = summary["sensitivity"]["difference"]
    primary = delta["best_original"]
    paper = delta["substring_paper"]
    context = delta["ocr_context_only"]
    hits = queue_gain(summary["methods"])
    cutoff = summary["calibration"][PRIMARY]["raw"]["selective"]["0.01"]
    cal = summary["calibration"][PRIMARY]["frozen"]
    alt = summary["calibration"]["mean"]["frozen"]
    rule = summary["replacements"]["geometric_extension"]
    high = [r for r in rows if r["high"]]
    opened = [r for r in ordered(rows, PRIMARY)[: ceil(len(rows) / 10)] if r["high"]]
    errors = sum(r["wrong"] for r in high)
    caught = sum(r["wrong"] for r in opened)
    checks = {
        "primary": {
            "errors": ranking["positive"] >= 30,
            "fixed_budget": hits["gain"] > 0,
            "ap": meets(ranking["ap"], 0.6),
            "gain": meets(primary["point"], 0.05),
            "lower": positive(primary["boot"]["low"]),
            "coverage_of_resamples": primary["boot"]["valid"] >= 3800,
            "recall": meets(ranking["review"][10]["recall"], 0.6),
        },
        "ocr_context_only": {
            "gain": meets(context["point"], 0.03),
            "lower": positive(context["boot"]["low"]),
        },
        "context": {"gain": meets(paper["point"], 0.03), "lower": positive(paper["boot"]["low"])},
        "extension": {
            "count": rule["changed"] >= 10,
            "precision": meets(rule["precision"], 0.90),
            "damage": rule["damaged"] <= 1,
            "gain": positive(delta["substring_best"]["point"]),
        },
        "selective": {
            "coverage": meets(cutoff["coverage"], 0.70),
            "accuracy": meets(cutoff["accuracy"], 0.995),
        },
        "calibration": {"ece": cal["ece"] <= 0.02, "brier": cal["brier"] < alt["brier"]},
        "agreement": {
            "errors": errors >= 20,
            "recall": errors > 0 and 2 * caught >= errors,
            "effort": bool(high) and len(opened) * 10 <= len(high),
        },
    }
    extension_cases = [
        dict(
            id=r["id"],
            scan=r["scan"],
            original=r["reads"]["original"],
            proposed=r["side"]["reading"],
            reference=r["label"],
        )
        for r in rows
        if r["scores"]["repeat"]
    ]
    if len(extension_cases) != rule["changed"]:
        raise ArithmeticError("Not every corroborated extension was counted")
    return dict(
        checks=checks,
        queue=hits,
        meets={k: all(v.values()) for k, v in checks.items()},
        global_queue_high_agreements=dict(
            high=len(high),
            errors=errors,
            reviewed=len(opened),
            caught=caught,
            recall=ratio(caught, errors),
            effort=ratio(len(opened), len(high)),
        ),
        extensions=extension_cases,
    )


def by_scan(rows):
    fields = {}
    opened = {r["id"] for r in ordered(rows, PRIMARY)[: ceil(len(rows) / 10)]}
    for r in rows:
        c = fields.setdefault(r["scan"], Counter())
        c.update(
            n=1,
            wrong=int(r["wrong"]),
            reviewed=int(r["id"] in opened),
            caught=int(r["id"] in opened and r["wrong"]),
            short=int(r["short"]),
            edge=r["scores"]["warning"],
            extension=r["scores"]["repeat"],
        )
    return fields
