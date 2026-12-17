"""Optional challenges to a table finding before it reaches a reviewer.

The earlier profiles remain callable as measured. This layer can withdraw
a decision, or flag a local omission. It never promotes a word to supported
and never supplies an automatic edit.
"""

from __future__ import annotations

from collections import Counter

from .audit import PRIORITY, audit
from .marks import at_margin
from .opening import opening_certificate
from .ownership import inspect_ownership
from .source import load

PROFILE = "guarded/1"


def _open(item, gray):
    pair = item["evidence"].get("comparison")
    if not pair or item["status"] != "supported" or pair.get("preference") != -1:
        return None
    # The common closed-paper condition requires the same single change
    # in all the source-sized hypotheses. Unsupported comparisons abstain
    # from the extra test and retain their ordinary evidence.
    try:
        record = opening_certificate(pair, page=gray)
    except ValueError:
        return None
    h = record["box"][3] - record["box"][1]
    if record["k"] < 2 or 8 * record["k"] < h:
        return None
    # At least one *complete* paper path must also be bright in every rival
    # view and cross a pixel that is ink in every claimed view.
    if not any(c["min_a"] >= record["thresholds"][1] for c in record["shared"]["crossings"]):
        return None
    return {"kind": "opening", "alternative": pair["labels"][1], "test": record}


def _challenge(item, gray):
    if item["kind"] != "number" or item["status"] == "flag" or "input_box" in item:
        return
    test = at_margin(gray, item["box"], item["text"])
    if test is None:
        test = _open(item, gray)
    if test is None:
        return
    evidence = item["evidence"]
    test["original_status"] = item["status"]
    test["original_reason"] = item["reason"]
    test["original_score"] = evidence.get("review_score", 0)
    evidence["challenge"] = test
    item["suggestion"] = None
    evidence["warnings"] = sorted(set(evidence.get("warnings", ())) | {test["kind"]})
    if test["kind"] == "opening":
        item["status"] = "abstain"
        item["reason"] = (
            "The closest rendering seals a region where the scan has open paths to the edge. "
            "A damaged stroke could do this too. Inspect the two shapes."
        )
        evidence["review_score"] = 0.40
    elif test["test"]["minimum_erased"] >= 2:
        item["status"] = "flag"
        item["reason"] = (
            "A faint mark inside this field appears when the crop includes one more pixel of "
            "white paper. All tested impressions fit better than blank paper. Check for damage."
        )
        # The earlier profile assigns 0.78 to a fully legible faint mark.
        evidence["review_score"] = 0.78
    else:
        item["status"] = "abstain"
        item["reason"] = (
            "Including a white border changed the visible mark count. The local comparison "
            "cannot reliably distinguish the proposed mark from blank paper."
        )
        evidence["review_score"] = max(0.0, test["original_score"])


def _compact(item):
    evidence = item["evidence"]
    evidence.pop("rasters", None)
    pair = evidence.get("comparison", {})
    pair.pop("witness", None)
    pair.pop("envelope", None)
    if "challenge" in evidence:
        record = evidence["challenge"]["test"]
        for key in ("stamps", "references", "source"):
            record.pop(key, None)


def verify_guarded(
    source,
    claims=None,
    *,
    dpi=180,
    pages=None,
    coverage=None,
    adapt=True,
    share_typography=False,
    embed=True,
    detail=True,
    title=None,
    check_edges=True,
    points="auto",
    replicated=True,
):
    """Review with table typography, then test for conflicting visual evidence.

    Uses the same inputs as audit(). The evidence of a changed decision
    includes the base status. A compact result omits the source and model
    planes required for independently rechecking the local proofs.
    """
    result = audit(
        source,
        claims,
        dpi=dpi,
        pages=pages,
        coverage=coverage,
        adapt=adapt,
        share_typography=share_typography,
        embed=embed,
        detail=True,
        title=title,
        check_edges=check_edges,
        points=points,
        replicated=replicated,
    )
    images, sha, _ = load(source, dpi=dpi, pages=pages)
    if sha != result["source"]["sha256"]:
        raise ValueError("Source changed during the challenge pass")
    result["settings"].update(profile=PROFILE, detail=bool(detail), envelope=bool(detail))
    counts = Counter()
    for p, image in zip(result["pages"], images, strict=True):
        if p["sha256"] != image.digest or p["page"] != image.index:
            raise ValueError("Source raster changed during the challenge pass")
        if p["relations"]:
            # The SDK gives relation keys in input order after words,
            # followed by the coverage observations. Do not deduplicate
            # relations on repeated IDs or infer their order from scores.
            original = sorted(
                (f for f in p["findings"] if "text" not in f),
                key=lambda f: int(f["key"].split(".")[-1]),
            )
            checks = inspect_ownership(
                image.gray, p["words"], p["relations"], observations=original
            )
            for before, after in zip(original, checks, strict=True):
                if "ownership" in after["evidence"]:
                    before.update(after)
        for item in p["findings"]:
            _challenge(item, image.gray)
            if not detail:
                _compact(item)
            counts[item["status"]] += 1
        p["findings"].sort(
            key=lambda f: (
                PRIORITY[f["status"]],
                -f["evidence"].get("review_score", 0.0),
                int(f["key"].split(".")[-1]),
            )
        )
    result["summary"].update({k: counts[k] for k in PRIORITY})
    return result
