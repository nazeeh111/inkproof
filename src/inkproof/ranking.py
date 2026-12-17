"""Counterfactual tournaments on one fixed field, with an explicit reject option.

Candidates enter only after typography estimation. The returned loss order
is nominal. A decision also needs a strict preference over every rival under
the full shared blend and every change of a single source sample.
"""

from __future__ import annotations

from hashlib import sha256

import numpy as np

from .atlas import Field, fit
from .claims import normalize_page
from .numeric import ALPHABET, DIGITS, raster, reading
from .samples import repetition, sample_bounds
from .segments import segment
from .source import load
from .window import MAX_AREA, MAX_SIDE, VIEWS, _views
from .witness import make_witness


def _candidates(values):
    if (
        not isinstance(values, (list, tuple))
        or not 2 <= len(values) <= 12
        or not all(
            isinstance(v, str)
            and 1 <= len(v) <= 32
            and set(v) <= set(ALPHABET)
            and any(c in DIGITS for c in v)
            for v in values
        )
        or len(set(values)) != len(values)
    ):
        raise ValueError("Supply 2–12 different numeric strings of at most 32 characters each")
    # Stable order even on visually indistinguishable inputs.
    return sorted(values)


def _fit_fields(gray, boxes, page=1, *, adapt=True):
    """Shared page-specific fit for batch evaluation. Only coordinates and pixels allowed."""
    fields = {}
    for key, box in sorted(boxes.items(), key=lambda item: tuple(item[1])):
        x, y, r, b = box
        patch = gray[y:b, x:r]
        fields[key] = Field(page, key, tuple(box), segment(patch))
    fit(list(fields.values()), adapt=adapt)
    return fields


def _rank_field(field, observed, readings, repeat, *, detail=True):
    labels = _candidates(readings)
    info = dict(
        schema="inkproof.rank/1",
        status="abstain",
        decision=None,
        page=field.page,
        box=list(field.box),
        choices=labels,
        repeat=list(repeat),
        source_crop_sha256=sha256(observed.tobytes()).hexdigest(),
        ranking=[],
        comparisons=[],
        blocked=[],
    )
    if not field.readings or len(field.strip.marks) > 64:
        return dict(info, reason="No dependable numeric alignment")
    if max(observed.shape) > MAX_SIDE or observed.size > MAX_AREA:
        return dict(info, reason="The field exceeds the bounded comparison frame")
    paper = field.strip.paper
    nominal = reading(field)
    info.update(paper=paper, face=field.face, dark=field.strip.dark, fold=field.fold)
    planes = {}
    for text in labels:
        plane, ops = raster(field, text, nominal, trace=detail)
        views = _views(plane, paper, "half_even")
        errors = observed.astype(np.int64) - views
        losses = (errors**2).sum((1, 2)).tolist()
        item = dict(text=text, loss=losses[0], losses=dict(zip(VIEWS, losses, strict=True)))
        if detail:
            item["operations"] = ops
        info["ranking"].append(item)
        planes[text] = plane
    info["ranking"].sort(key=lambda v: (v["loss"], v["text"]))
    winner, *rivals = info["ranking"]
    top = winner["text"]
    info["nominal_margin"] = rivals[0]["loss"] - winner["loss"]
    if field.strip.height < 9:
        info["blocked"].append("short")
    if "?" in nominal or set(field.strip.warnings) - {"edge_rule"}:
        info["blocked"].append("alignment")
    # Unlike open discovery the caller nominates every competing reading.
    # A high gap cannot rescue an alignment without complete digit evidence.
    if any(m.fragile for m in field.strip.marks):
        info["blocked"].append("touching")
    if any(sum(c in DIGITS for c in v) != len(field.readings) for v in labels):
        info["blocked"].append("digit_count")
    for other in rivals:
        name = other["text"]
        gap = other["loss"] - winner["loss"]
        if not gap:
            info["comparisons"].append(dict(rival=name, gap=0, lower=0, upper=0))
            continue
        receipt = make_witness(
            observed, planes[top], planes[name], box=field.box, labels=[top, name]
        )
        probes = {k: winner["losses"][k] - other["losses"][k] for k in VIEWS}
        fixed = dict(
            witness=receipt,
            models={"paper": paper},
            probes=probes,
            box=receipt["box"],
            labels=receipt["labels"],
            preference=-1,
        )
        evidence = sample_bounds(fixed, repeat=repeat)
        test = dict(rival=name, gap=gap, lower=evidence["lower"], upper=evidence["upper"])
        if detail:
            test["certificate"] = evidence
        info["comparisons"].append(test)
    low = min(t["lower"] for t in info["comparisons"])
    high = min((t["upper"] for t in info["comparisons"] if t["upper"] is not None), default=None)
    info["minimum_changes"] = {"lower": low, "upper": high}
    if low < 2:
        info["blocked"].append("unstable" if info["nominal_margin"] else "tie")
    if info["blocked"]:
        return dict(info, reason="At least one required alignment or stability condition failed")
    return dict(
        info,
        status="preferred",
        decision=top,
        reason="Lowest squared error against every supplied rival, even after one sample edit",
    )


def rank_numeric(
    source, box, readings, *, context_boxes=(), page=1, dpi=180, adapt=True, detail=True
):
    """Rank 2–12 literal numeric possibilities and test every rival against the best.

    This is a closed set. All supplied choices can be wrong. A preference
    is conditional on the fixed templates and positions. Detail retains
    the individual arithmetic certificates, including their source crops.
    """
    labels = _candidates(readings)
    if type(page) is not int or page < 1 or type(adapt) is not bool or type(detail) is not bool:
        raise ValueError("Use a positive page number and Boolean options")
    if not isinstance(context_boxes, (tuple, list)) or len(context_boxes) > 400:
        raise ValueError("Use at most 400 additional unlabeled field rectangles")
    if not all(
        isinstance(b, (tuple, list)) and len(b) == 4 and all(type(k) is int for k in b)
        for b in [box, *context_boxes]
    ):
        raise ValueError("Expected four integer pixel coordinates per rectangle")
    images, sha, kind = load(source, dpi=dpi, pages=[page])
    image = images[0]
    claims = [
        dict(id=str(i), text="", box=list(coords)) for i, coords in enumerate([box, *context_boxes])
    ]
    words = normalize_page(image, {"words": claims})["words"]
    regions = {w["id"]: w["box"] for w in words}
    x, y, r, b = regions["0"]
    if any(
        (u - lft) * (d - t) > MAX_AREA or max(u - lft, d - t) > MAX_SIDE
        for lft, t, u, d in regions.values()
    ):
        raise ValueError("Each field must fit a 512 pixel side and 16,384 pixel area")
    if sum((u - lft) * (d - t) for lft, t, u, d in regions.values()) > 2_000_000:
        raise ValueError("Combined context exceeds two megapixels")
    frame = repetition(image.gray)
    fields = _fit_fields(image.gray, regions, page, adapt=adapt)
    result = _rank_field(fields["0"], image.gray[y:b, x:r], labels, frame, detail=detail)
    result.update(
        source={"type": kind, "sha256": sha, "dpi": dpi, "page_sha256": image.digest},
        context=[w["box"] for w in words if w["id"] != "0"],
        adapt=adapt,
    )
    return result
