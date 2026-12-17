"""Separate a small plus sign from a full-height digit on a numeric line."""

from __future__ import annotations


def plus_shape(cut, height):
    """Check both crossing strokes and leave tall fours to the digit model."""
    h, w = cut.shape
    if not (0.49 * height <= h <= 0.80 * height and 0.70 * h <= w <= 1.4 * h):
        return False
    cx = cut[:, int(w * 0.36) : max(int(w * 0.36) + 1, round(w * 0.64))]
    cy = cut[int(h * 0.36) : max(int(h * 0.36) + 1, round(h * 0.64)), :]
    beams = min(cx.mean(0).max(), cy.mean(1).max())
    k = max(1, round(min(w, h) * 0.23))
    corners = (cut[:k, :k], cut[-k:, :k], cut[:k, -k:], cut[-k:, -k:])
    return bool(beams > 0.6 and sum(v.mean() for v in corners) / 4 < 0.26)
