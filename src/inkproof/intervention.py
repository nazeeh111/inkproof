"""Run actual pipeline interventions on pairs of identical claimed readings."""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

from .engine import verify
from .raster import bounds
from .source import load


def _view(gray, box):
    x, y, r, b = box
    return gray[y:b, x:r]


def _match(first, second):
    a, b = first["box"], second["box"]
    if first["id"] == second["id"] or first["text"] != second["text"]:
        raise ValueError("Use distinct field IDs with the same literal claim")
    if a[2] - a[0] != b[2] - b[0] or a[3] - a[1] != b[3] - b[1]:
        raise ValueError("An exact control requires equal pixel dimensions. No resampling is done.")
    if max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3]):
        raise ValueError("Intervention fields cannot overlap")


def transfer_test(
    source, claims, first: str, second: str, *, dpi=180, adapt=True, check_edges=True
) -> dict[str, Any]:
    """Copy only pixels that differ and rerun the verifier under four conditions.

    A one-page, no-interpolation intervention. Each run keeps the entire claim
    record fixed. No OCR engine is rerun. The observations are not an estimate
    of natural accuracy, and a copied mark could also be a printing defect.
    """
    images, sha, kind = load(source, dpi=dpi)
    if len(images) != 1:
        raise ValueError("Use a single-page source for a transfer test")
    original = images[0].gray
    baseline = verify(
        original, claims, adapt=adapt, check_edges=check_edges, embed=False, detail=False
    )
    page = baseline["pages"][0]
    words = {w["id"]: w for w in page["words"]}
    if first not in words or second not in words:
        raise ValueError("Unknown field ID")
    _match(words[first], words[second])
    boxes = [words[k]["box"] for k in (first, second)]
    a, b = (_view(original, box) for box in boxes)
    different = a != b
    extent = bounds(different)
    if not extent:
        raise ValueError("The two source crops are identical")
    result = {
        "schema": "inkproof.transfer/1",
        "source_sha256": sha,
        "source_type": kind,
        "claims_sha256": page["claims_sha256"],
        "ids": [first, second],
        "boxes": boxes,
        "difference_box": list(extent),
        "different_pixels": int(different.sum()),
        "max_delta": int(np.abs(a.astype(np.int16) - b).max()),
        "settings": {"dpi": dpi, "adapt": adapt, "check_edges": check_edges},
        "conditions": [],
    }
    # Reuse the localized baseline claims even if they originally came from
    # unboxed text. This test intervenes only on the observed image.
    fixed = {k: page[k] for k in ("page", "words", "size", "relations", "coverage", "localization")}
    for role, sources in (
        ("original", (0, 1)),
        ("remove", (1, 1)),
        ("copy", (0, 0)),
        ("swap", (1, 0)),
    ):
        modified = original.copy()
        for target, index in zip(boxes, sources, strict=True):
            _view(modified, target)[different] = (a, b)[index][different]
        if role == "original":
            trial = baseline
        else:
            trial = verify(
                modified, fixed, adapt=adapt, check_edges=check_edges, embed=False, detail=False
            )
        if trial["pages"][0]["claims_sha256"] != page["claims_sha256"]:
            raise AssertionError("Intervention changed the claim record")
        observations = {item["ids"][0]: item for item in trial.findings if "text" in item}
        readings = []
        for k in (first, second):
            item = observations[k]
            evidence = item["evidence"]
            readings.append(
                {
                    "id": k,
                    "input": item["text"],
                    "proposal": evidence.get("proposal"),
                    "status": item["status"],
                    "score": evidence.get("review_score"),
                    "gap": evidence.get("comparison", {}).get("probes", {}).get("nominal"),
                }
            )
        result["conditions"].append(
            {
                "condition": role,
                "raster_sha256": hashlib.sha256(modified.tobytes()).hexdigest(),
                "source_indices": list(sources),
                "changed_pixels": int(np.count_nonzero(modified != original)),
                "observations": readings,
                "summary": trial["summary"],
            }
        )
    return result
