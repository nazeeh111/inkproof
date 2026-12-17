"""Exact per-literal CTC likelihood and the two preregistered comparisons."""

from __future__ import annotations

import math

import numpy as np

# A float32 frame can sum to slightly more than one. Preserve its mass.
ROUNDING = 2e-4


def check_frames(frames: np.ndarray, classes: int):
    """Reject logits, corrupted outputs and any change to the alphabet."""
    if (
        frames.ndim != 2
        or not len(frames)
        or frames.shape[1] != classes
        or not np.isfinite(frames).all()
        or frames.min() < 0
        or frames.max() > 1
        or not np.allclose(frames.sum(axis=1, dtype=np.float64), 1, atol=ROUNDING, rtol=0)
    ):
        raise ValueError("Expected complete CTC probability distributions")


def log_ctc(frames: np.ndarray, labels: list[int]) -> float:
    """Sum probabilities of all paths collapsing to labels. Blank index is zero.

    Call check_frames once on the original distribution before scoring both
    texts. Gathering columns here saves memory and never renormalizes them.
    """
    if any(k <= 0 or k >= frames.shape[1] for k in labels):
        raise ValueError("Expected nonblank label indices")
    states = np.zeros(2 * len(labels) + 1, dtype=int)
    states[1::2] = labels
    with np.errstate(divide="ignore"):
        logp = np.log(frames[:, states].astype(np.float64))
    alpha = np.full(len(states), -np.inf)
    alpha[0] = 0.0
    # A path may skip the intervening blank only between different labels.
    skip = (states[2:] != 0) & (states[2:] != states[:-2])
    for row in logp:
        incoming = alpha.copy()
        np.logaddexp(incoming[1:], alpha[:-1], out=incoming[1:])
        np.logaddexp(incoming[2:], alpha[:-2], out=incoming[2:], where=skip)
        alpha = incoming + row
    # A complete path ends on the final label or trailing blank.
    return float(np.logaddexp.reduce(alpha[-2:]))


def encode(value: float) -> float | str:
    if value == -math.inf:
        return "-inf"
    if not math.isfinite(value) or value > ROUNDING:
        raise ValueError("Invalid log probability")
    return value


def _decode(values: list) -> list[float]:
    if not isinstance(values, list) or len(values) != 2:
        raise ValueError("Expected exactly two likelihoods")
    out = []
    for x in values:
        if x == "-inf":
            out.append(-math.inf)
        elif type(x) in (float, int) and math.isfinite(x) and x <= ROUNDING:
            out.append(float(x))
        else:
            raise ValueError("Invalid log probability encoding")
    return out


def _winner(a, b):
    return "tie" if a == b else "first" if a > b else "second"


def choices(raw, clean, reason):
    """Return decisions based only on supplied scores. No access to references."""
    if raw is None:
        if clean is not None or reason not in ("alphabet", "crop_width"):
            raise ValueError("Missing raw likelihoods")
        return {"raw": "unavailable", "adjusted": "unavailable"}
    a, b = _decode(raw)
    adjusted = "unavailable"
    if clean is None:
        if reason != "render_width":
            raise ValueError("Missing clean likelihoods")
    else:
        x, y = _decode(clean)
        if min(x, y) == -math.inf:
            if reason != "zero_denominator":
                raise ValueError("Undefined render normalization")
        elif reason is not None:
            raise ValueError("Spurious unavailability")
        else:
            adjusted = _winner(a - x, b - y)
    return {"raw": _winner(a, b), "adjusted": adjusted}
