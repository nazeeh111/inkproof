"""A second, optional review profile for printed tables.

Keep the first study's verify() callable intact. This profile can challenge a
mark separately from the surrounding digit identities. Page geometry is
supplied information. A verified *difference* is never a verified replacement.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from . import atlas
from .engine import _decide, _is_number, verify
from .lattice import as_record, forecast
from .numeric import DIGITS
from .page_glyph import supplement
from .points import Forecaster, _cut, challenge
from .report import image_url
from .segments import segment
from .source import load

PROFILE = "table/1"
PRIORITY = {"flag": 0, "abstain": 1, "supported": 2}


def _make_point(item, old, prediction, detail):
    """Attach a scoped counterfactual, keeping digits outside this test."""
    comp = item["comparison"]
    meta = comp["models"]
    a, b = comp["labels"]
    evidence = {
        "basis": "pixels",
        "warnings": ["punctuation_only"],
        "comparison": comp,
        "proposal": b,
        "review_score": round(0.60 + 0.40 * item["strength"], 6),
        "shape_similarity": round(item["match"], 6),
        "minimum_split_margin": round(item["margin"], 6),
        "ranking": [],
        "scope": "point",
    }
    if meta["fit"] == "withheld cell":
        evidence["forecast"] = as_record(prediction, old["page"])
    if detail:
        evidence["rasters"] = [image_url(item["left"]), image_url(item["right"])]
    return {
        "status": "flag",
        "kind": "point",
        "suggestion": None,
        "text": a,
        "evidence": evidence,
        "reason": "A compact mark at the predicted position fits better than the submitted reading. Check its shape and placement. The digits are outside this comparison.",
    }


def _resolve(field, gray, page, forecaster, prediction):
    """An empty punctuation layer is a claim about presence, with no digit labels.

    Use it as a control before testing the claimed word. A predicted raised
    point can resolve the position of an otherwise untyped or dash-like mark.
    """
    if not field or not field.readings:
        return None
    key = field.key
    tests = forecaster.slots.get(key, ())
    if not tests:
        return None
    n = tests[0].length
    baseline = challenge(page, gray, key, "0" * n, forecaster, detail=False, withheld=prediction)
    if not baseline:
        return None
    meta = baseline["comparison"]["models"]
    expected = meta["observed_box"]
    proposed = meta["b"][0]["glyph"]
    # Only replace a small non-digit at the *same* coordinates. Never
    # rewrite a digit label using another cell's text.
    for mark in field.strip.marks:
        current = atlas._mark_box(field, mark.rect)
        if current == expected and mark.kind in ("?", "-", "·", ".") and mark.kind != proposed:
            was = mark.kind
            mark.kind = proposed
            return {
                "from": was,
                "to": proposed,
                "box": expected,
                "basis": meta["fit"],
                "donors": meta["b"][0]["donors"],
                "column_donors": meta["column_donors"],
            }
    return None


def _reconsider(item, old):
    """Require legible rivals, and keep ambiguous punctuation out of repairs."""
    if item["kind"] != "number":
        return
    e = item["evidence"]
    warnings = e.get("warnings", [])
    pair = e.get("comparison", {})
    original = item["text"]
    alt = e.get("proposal") or ""
    if "?" in alt:
        item.update(
            status="abstain",
            suggestion=None,
            reason="One of the small marks is unclassified. No literal alternative can be verified.",
        )
        e.pop("comparison", None)
        e.pop("rasters", None)
        e.pop("proposal", None)
        e["ranking"] = []
        e["review_score"] = 0.0
        return
    if item["status"] == "flag":
        # Do not suggest an entire numeral on the strength of one mark.
        bad_marks = (
            any(c in original for c in "·,.-−")
            and any(c in alt for c in "·,.-−")
            and [i for i in original if i not in DIGITS] != [i for i in alt if i not in DIGITS]
        )
        if bad_marks or ("touching" in warnings and "ambiguous" in warnings):
            item["status"] = "abstain"
            item["reason"] = (
                "The mark type or segmentation is uncertain. The word comparison alone is insufficient."
            )
            e["review_score"] = min(e.get("review_score", 0.0), 0.30)
        if (
            item["status"] != "flag"
            or warnings
            or original != original.strip()
            or old["suggestion"] != item["suggestion"]
            or e.get("generic") != item["suggestion"]
            or pair.get("flip_pixels", 0) < 4
        ):
            item["suggestion"] = None


def _fields(report, images, replicated):
    groups = defaultdict(list)
    views = {}
    identifiers = {}
    for p, image in zip(report["pages"], images, strict=True):
        if p["sha256"] != image.digest:
            raise ValueError("Source changed during the second pass")
        ix = p["page"]
        identity = identifiers.setdefault(image.digest, ix)
        existing = {i["ids"][0]: i for i in p["findings"] if "text" in i}
        for word in p["words"]:
            if word["mode"] not in ("auto", "number"):
                continue
            key = word["id"]
            box = tuple(existing[key]["box"])
            f = atlas.Field(ix, key, box, segment(_cut(image.gray, box)), identity=identity)
            views[(ix, key)] = f
            if 0 < len(f.strip.marks) <= 128:
                groups[0 if report["settings"]["share_typography"] else ix].append(f)
    for pool in groups.values():
        atlas.fit(pool, adapt=report["settings"]["adapt"])
        if replicated and report["settings"]["adapt"]:
            supplement(pool)
    return views


def audit(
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
    """Run the table review profile with the same inputs and Report as verify().

    points='auto' tests forecasts using a fully withheld cell when possible
    and checks independently fitted gaps otherwise. 'row', 'gap' and 'off'
    are diagnostic ablations. A flag on a point is never a full correction.
    """
    if points not in ("auto", "row", "gap", "off"):
        raise ValueError("Choose auto, row, gap or off for point verification")
    report = verify(
        source,
        claims,
        dpi=dpi,
        pages=pages,
        coverage=coverage,
        adapt=adapt,
        share_typography=share_typography,
        embed=embed,
        detail=detail,
        title=title,
        check_edges=check_edges,
    )
    report["settings"].update(profile=PROFILE, points=points, replicated=bool(replicated))
    images, sha, _ = load(source, dpi=dpi, pages=pages)
    if sha != report["source"]["sha256"]:
        raise ValueError("Source changed during the second pass")
    views = _fields(report, images, replicated)
    counts = Counter()
    for page, image in zip(report["pages"], images, strict=True):
        ix = page["page"]
        gray = image.gray
        boxes = {w["id"]: w["box"] for w in page["words"] if (ix, w["id"]) in views}
        peers = (
            Forecaster(
                gray, boxes.items(), register={"auto": "xy", "row": True, "gap": False}.get(points)
            )
            if adapt and points != "off" and len(boxes) >= 7
            else None
        )
        words = {w["id"]: w for w in page["words"]}
        for old in page["findings"]:
            if "text" not in old:
                continue
            key = old["ids"][0]
            word = words[key]
            f = views.get((ix, key))
            if f is None or not word["text"].strip() or old["kind"] in ("region", "blank"):
                continue
            if "input_box" in old:
                # Keep the original edge intervention and its ownership warning.
                old["suggestion"] = None
                continue
            replacement = None
            support = None
            if peers is not None and peers.slots.get(key):
                pred = forecast(key, word["box"], peers.marks) if points == "auto" else None
                result = challenge(ix, gray, key, word["text"], peers, detail=detail, withheld=pred)
                if result:
                    replacement = _make_point(result, old, pred, detail)
                elif _is_number(word):
                    support = _resolve(f, gray, ix, peers, pred)
            if replacement is None:
                if not _is_number(word):
                    continue
                replacement, a, b = _decide(word, _cut(gray, word["box"]), f, detail)
                if detail and a is not None:
                    replacement["evidence"]["rasters"] = [
                        image_url(a),
                        image_url(b) if b is not None else None,
                    ]
                if support is not None:
                    replacement["evidence"]["mark_evidence"] = support
                    replacement["suggestion"] = None
                _reconsider(replacement, old)
            if page["localization"] == "estimated":
                replacement["suggestion"] = None
                replacement["evidence"]["warnings"].append("estimated_box")
            old.update(replacement)
        page["findings"].sort(
            key=lambda f: (
                PRIORITY[f["status"]],
                -f["evidence"].get("review_score", 0.0),
                int(f["key"].split(".")[-1]),
            )
        )
        counts.update(f["status"] for f in page["findings"])
    report["summary"].update({k: counts[k] for k in PRIORITY})
    return report
