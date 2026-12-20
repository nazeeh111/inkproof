"""Optional integer bilinear resampling for repeatable PP-OCRv6 inputs.

The historical CTC studies use the model adapter's default OpenCV resize.
Keep that branch unchanged. Here the centers map exactly, edge coordinates
are clamped and the final channel value is rounded to nearest, ties up.
"""

from __future__ import annotations

import numpy as np

from .conditional import PPReader


def _axis(count, target):
    # In units of 1/(2*target) pixels, map centers before clipping.
    d = 2 * target
    offset = (2 * np.arange(target, dtype=np.int64) + 1) * count - target
    i, f = np.divmod(offset.clip(0, d * (count - 1)), d)
    return i, np.minimum(i + 1, count - 1), f, d


def resize_bgr(crop):
    """Return a 48-high 8-bit BGR image for the portable reader."""
    if crop.mode != "RGB" or crop.height < 1 or crop.width < 1:
        raise ValueError("Supply a non-empty RGB crop")
    w = (48 * crop.width + crop.height - 1) // crop.height
    if w > 4096:
        raise ValueError("Crop aspect ratio exceeds 4096:48")
    left, right, x, dx = _axis(crop.width, w)
    top, bottom, y, dy = _axis(crop.height, 48)
    image = np.asarray(crop)[:, :, ::-1]
    # Gather at most 4*48*w samples per channel regardless of source size.
    fx = x[None, :, None]
    fy = y[:, None, None]

    def row(j):
        return (dx - fx) * image[j[:, None], left] + fx * image[j[:, None], right]

    den = dx * dy
    return (((dy - fy) * row(top) + fy * row(bottom) + den // 2) // den).astype(np.uint8)


def tensor(crop):
    a = resize_bgr(crop)
    w = a.shape[1]
    out = np.zeros((1, 3, 48, max(320, w)), dtype=np.float32)
    out[0, :, :, :w] = (a.transpose(2, 0, 1).astype(np.float32) / 255 - 0.5) / 0.5
    return out


class PortablePPReader(PPReader):
    """Change only the resampling step upstream of the same network and CTC."""

    def __init__(self, models):
        super().__init__(models)
        self.settings["preprocess"] = self.settings["preprocess"].replace(
            "BGR linear resize", "BGR integer bilinear v1 (centered, clamp, half up) resize"
        )

    def infer(self, crop):
        return self.net.run(None, {self.input: tensor(crop)})[0][0]
