"""Tie-breaking digit shapes under print and sampling variability.

Only receives observed mark patches and appearance costs. The optional
checkpoint contains linear coefficients derived from the seven bundled
typefaces. This model never sees the transcription or a development label.
Discriminant distances are reported in arbitrary units and have no probability interpretation.

To regenerate the optional checkpoint in this directory:
    python scan_projection.py assets/scan_projection.npz
"""

from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from inkproof.raster import FACES, bounds, stretch, typeset
from inkproof.segments import PH, PW

SEED = 3994
DRAWS = 40
SHRINKAGE = 0.18
MAX_REORDER = 0.04
SLOPE = 0.0005


def _scan(glyph, rng, height, blur):
    """Render a single printed digit with independent nuisance draws."""
    h, w = glyph.shape
    gain = rng.uniform(-0.7, 0.95)
    kernel = np.ones((3, 3), np.uint8)
    adjusted = cv2.dilate(glyph, kernel) if gain > 0 else cv2.erode(glyph, kernel)
    glyph = glyph * (1 - abs(gain)) + adjusted * abs(gain)
    sx = height / h * rng.uniform(0.91, 1.09)
    sy = height / h
    shear = rng.uniform(-0.10, 0.10)
    tx = rng.uniform(-0.5, 0.5) + 4
    ty = rng.uniform(-0.5, 0.5) + 4
    matrix = np.array([[sx, sy * shear, tx - shear * height * 0.5], [0.0, sy, ty]], np.float32)
    shape = (int(sx * w + 9), height + 9)
    hi = cv2.warpAffine(glyph, matrix * 3, (shape[0] * 3, shape[1] * 3), flags=cv2.INTER_LINEAR)
    lo = cv2.resize(hi, shape, interpolation=cv2.INTER_AREA)
    lo = cv2.GaussianBlur(lo, (7, 7), blur)
    noisy = lo + rng.normal(0.0, rng.uniform(0.0, 0.06), lo.shape).astype(np.float32)
    ink = np.clip(noisy / (max(np.max(lo), 0.2) * rng.uniform(0.74, 1.07)), 0.0, 1.0)
    rect = bounds(ink > 0.47)
    if not rect:
        return None
    left, top, right, bottom = rect
    return stretch(ink[top:bottom, left:right], PW, PH), (right - left) / (bottom - top)


def _features(samples: np.ndarray, aspects: np.ndarray) -> np.ndarray:
    """Regional density, signed and unsigned gradients, and aspect ratio."""
    patch = samples.reshape(len(samples), PH // 2, 2, PW // 2, 2).mean((2, 4)).astype(np.float64)
    patch -= patch.mean((1, 2), keepdims=True)
    patch /= np.maximum(0.06, patch.std((1, 2), keepdims=True))
    dy, dx = np.gradient(patch, axis=(1, 2))
    channels = np.concatenate([patch, dy, dx, np.abs(dy), np.abs(dx)], axis=1)
    return np.column_stack(
        (channels.reshape(len(samples), -1), 2 * np.log(np.maximum(aspects, 0.05)))
    )


def train(*, draws: int = DRAWS, seed: int = SEED):
    """Fit shrinkage LDA under a sampled imaging model, with equal class priors."""
    # Match the renderer's optional footless variant without introducing a
    # runtime circular import from the atlas.
    from inkproof.atlas import _unfooted

    rng = np.random.default_rng(seed)
    samples, aspects, labels = [], [], []
    for digit in range(10):
        for face in FACES:
            glyph = typeset(str(digit), face)
            stem = _unfooted(glyph) if digit == 1 else glyph
            for i in range(draws):
                height = int(rng.choice([9, 10, 11, 12, 13, 15, 17, 20, 24, 28, 32]))
                blur = rng.uniform(0.14, 0.88)
                result = _scan(glyph if i % 2 else stem, rng, height, blur)
                if result:
                    samples.append(result[0])
                    aspects.append(result[1])
                    labels.append(digit)
    x = _features(np.stack(samples), np.array(aspects))
    y = np.array(labels)
    centers = np.stack([x[y == d].mean(0) for d in range(10)])
    residual = x - centers[y]
    scatter = residual.T @ residual / len(x)
    scale = np.trace(scatter) / scatter.shape[0]
    cov = (1 - SHRINKAGE) * scatter + np.eye(scatter.shape[0]) * (scale * SHRINKAGE)
    weights = np.linalg.solve(cov, centers.T)
    offset = 0.5 * (weights * centers.T).sum(0)
    return weights, offset


@lru_cache(maxsize=1)
def _model():
    path = Path(__file__).with_name("assets") / "scan_projection.npz"
    if not path.exists():
        return train()
    with np.load(path, allow_pickle=False) as data:
        return data["weights"], data["offset"]


def scores(samples: np.ndarray, aspects: np.ndarray) -> np.ndarray:
    """Return ascending relative costs for all ten readings of each mark."""
    samples, aspects = np.asarray(samples), np.asarray(aspects)
    if samples.shape != (len(samples), PH, PW) or aspects.shape != (len(samples),):
        raise ValueError("Expected one normalized mark and aspect ratio per row")
    weights, offset = _model()
    value = np.empty((len(samples), 10), np.float64)
    # Bound the transient five-channel tensor even on dense tables.
    for start in range(0, len(samples), 512):
        chunk = slice(start, start + 512)
        block = offset - _features(samples[chunk], aspects[chunk]) @ weights
        value[chunk] = block - block.min(1, keepdims=True)
    return value


def resolve(costs, samples, aspects, heights):
    """Reorder only weakly separated digits of size 8 to 17 source pixels.

    If no rank reversal occurs this returns the original ten costs. On a
    reversal the new minimum cannot be smaller than the original minimum.
    The mask lets the caller suppress suggestions for disputed positions.
    Leave pixel templates unchanged and still require the independent
    source-sized witness before making a decision.
    """
    costs = np.asarray(costs)
    heights = np.asarray(heights)
    if costs.shape != (len(heights), 10):
        raise ValueError("Expected one row of ten costs per mark")
    active = (heights >= 8) & (heights <= 17)
    changed = np.zeros(len(costs), bool)
    if not active.any():
        return costs, changed
    active &= np.partition(costs, 1, axis=1)[:, 1] < costs.min(1) + MAX_REORDER
    if not active.any():
        return costs, changed
    aux = scores(np.asarray(samples)[active], np.asarray(aspects)[active])
    ranked = costs.copy()
    ranked[active] += np.minimum(MAX_REORDER, SLOPE * aux)
    changed[active] = ranked[active].argmin(1) != costs[active].argmin(1)
    ranked[~changed] = costs[~changed]
    return ranked, changed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recompute a synthetic-font linear discriminant")
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    weights, offset = train()
    args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
    np.savez(args.checkpoint, weights=weights, offset=offset)
