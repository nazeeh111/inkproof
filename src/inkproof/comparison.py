"""Make and replay source-sized counterfactuals, with bounded nuisance checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .witness import make_witness, measure


def gray_ink(ink: np.ndarray, paper: int, dark: int) -> np.ndarray:
    return np.clip(np.rint(paper - (paper - dark) * ink), 0, 255).astype(np.uint8)


def _shift(raster, x, y, background):
    h, w = raster.shape
    mat = np.asarray([[1, 0, x], [0, 1, y]], np.float32)
    return cv2.warpAffine(raster, mat, (w, h), flags=cv2.INTER_LINEAR, borderValue=int(background))


@dataclass
class Pair:
    a: str
    b: str
    left: np.ndarray
    right: np.ndarray
    meta: dict[str, Any]


def compare(source, box, pair: Pair, paper, *, detail=True):
    """Compare in original pixel units, restricting to changed support + margin."""
    left, right = pair.left, pair.right
    changed = np.where(left != right)
    if not len(changed[0]):
        return {
            "visible_difference": False,
            "preference": 0,
            "stable": False,
            "scale": 0.0,
            "models": pair.meta,
            "labels": [pair.a, pair.b],
            "box": list(box),
        }
    y, x = changed
    x0, y0 = max(0, int(x.min()) - 2), max(0, int(y.min()) - 2)
    x1, y1 = min(source.shape[1], int(x.max()) + 3), min(source.shape[0], int(y.max()) + 3)
    region = [int(box[0] + x0), int(box[1] + y0), int(box[0] + x1), int(box[1] + y1)]
    src, crop_a, r = [im[y0:y1, x0:x1] for im in (source, left, right)]
    # Store the unadjusted pair. Check four half-pixel offsets and a second
    # optical blur on both templates, with the original observation fixed.
    stats = measure(src, crop_a, r)
    direction = int(np.sign(stats["gap"]))
    scale = float(stats["gap"] / max(1, stats["separation"]))
    probes = [("nominal", stats["gap"])]
    thresholds = {"nominal": stats["flip_pixels"]}
    for dx, dy in ((0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5), (0, 0)):
        if dx or dy:
            a, b = (_shift(im, dx, dy, paper) for im in (crop_a, r))
            label = f"shift({dx:g},{dy:g})"
        else:
            a, b = (cv2.GaussianBlur(im, (3, 3), 0.65) for im in (crop_a, r))
            label = "blur(0.65)"
        xx = src.astype(np.int32)
        gap = int(((xx - a) ** 2 - (xx - b) ** 2).sum())
        probes.append((label, gap))
        if detail:
            # For a common unknown nuisance state, one counterexample is
            # enough to invalidate uniform preference. The union of finite
            # pairwise attack sets has distance equal to their minimum.
            thresholds[label] = _sparse_limit(xx, a, b, direction, gap)
    out = {
        "box": region,
        "labels": [pair.a, pair.b],
        "visible_difference": True,
        "preference": direction,
        "scale": round(scale, 6),
        "stable": all(direction * v > 0 for _, v in probes),
        "probes": dict(probes),
        "models": pair.meta,
        "flip_pixels": stats["flip_pixels"],
        "flip_side": stats["flip_patch"]["side"] if stats["flip_patch"] else 0,
    }
    if detail:
        smallest = min(thresholds, key=thresholds.get)
        out["envelope"] = {
            "lower_gap": min(v for _, v in probes),
            "upper_gap": max(v for _, v in probes),
            "first_failure": smallest,
            "uniform_flip_pixels": thresholds[smallest],
            "by_probe": thresholds,
        }
        out["witness"] = make_witness(src, crop_a, r, box=region, labels=(pair.a, pair.b))
    return out


def _sparse_limit(src, a, b, direction, gap):
    """First number of replacements for which one shared probe can fail."""
    if direction * gap <= 0:
        return 0
    slope = 2 * direction * (b.astype(np.int32) - a)
    capacity = np.maximum(slope * src, slope * (src - 255))
    total = np.sort(capacity.ravel())[::-1].cumsum(dtype=np.int64)
    return int(np.searchsorted(total, abs(gap))) + 1
