"""Review priority for a fixed reading across five margins of a number.

Input is the inspectable report of a single reader. The highest available
support is deliberately favorable to the claim. Even high support cannot
confirm a reading. A strong geometric contradiction can take precedence
when two controlled pairs reproduce the same exact digit extension.
"""

from __future__ import annotations

import re

VIEWS = ("original", "paper", "left", "right", "wide")


def extension(views):
    """Detect a repeatable, one-sided extension of a numeric greedy read."""
    words = {k: views[k]["greedy"]["text"].strip() for k in VIEWS}
    orig, wide = words["original"], words["wide"]
    if words["paper"] != orig or not re.fullmatch(r"[0-9]+(?:[.,·][0-9]+)?", orig):
        return None
    if len(wide) <= len(orig):
        return None
    for side, other in (("left", "right"), ("right", "left")):
        if words[side] != wide or words[other] != orig:
            continue
        extra = len(wide) - len(orig)
        added = wide[:extra] if side == "left" else wide[len(orig) :]
        if not re.fullmatch("[0-9]+", added):
            continue
        if (added + orig if side == "left" else orig + added) == wide:
            return {"side": side, "extra": added, "reading": wide}
    return None


def context_priority(record):
    """Inspect the *original greedy claim* without accepting or changing it.

    Returns uncalibrated ranking scores, a geometric warning, and an optional
    alternative to inspect. A literal with modeled support in any context can
    still be a clipped substring. Empty or unsupported outputs receive maximum review priority.
    """
    views = record["views"]
    if "claim" in record and record["claim"] != views["original"]["greedy"]["text"]:
        raise ValueError("Review priority expects the original greedy reading")
    geometry = record["geometry"]
    candidate = extension(views)
    edge = geometry["edges"].get(candidate["side"]) if candidate else None
    alarm = edge is not None and edge["distance"] > geometry["allowance"]
    score = None
    if all(views[k]["support"] for k in VIEWS):
        support = [views["original"]["support"]["literal"]]
        support.extend(views[k]["support"]["substring"] for k in VIEWS[1:])
        score = 1.0 - max(support)
    return {
        "doubt": score,
        "priority": 1.0
        if alarm or score is None or not views["original"]["greedy"]["text"].strip()
        else score,
        "boundary_warning": geometry["status"] == "inspect",
        "extension": candidate,
        "corroborated_extension": alarm,
        "caveat": "Ranking scores only. A matching substring may be incomplete. Verify ownership on the source page.",
    }
