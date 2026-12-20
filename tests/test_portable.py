"""Independent per-channel rational oracle for the portable resizer."""

import math
from fractions import Fraction

import numpy as np
import pytest
from PIL import Image

from inkproof.portable import resize_bgr, tensor
from inkproof.reader import SeparatorReader


def mix(length, output, x):
    t = Fraction((2 * x + 1) * length, 2 * output) - Fraction(1, 2)
    lo = math.floor(t)
    weight = t - lo
    return [(max(0, lo), 1 - weight), (min(length - 1, lo + 1), weight)]


@pytest.mark.parametrize(
    "width,height", [(1, 1), (9, 10), (6, 5), (3, 96), (203, 61), (14, 71), (255, 24)]
)
def test_rational_bilinear(width, height):
    a = np.random.default_rng(400 + width).integers(0, 256, (height, width, 3), dtype=np.uint8)
    image = Image.fromarray(a)
    b = resize_bgr(image)
    w = math.ceil(48 * width / height)
    assert b.shape == (48, w, 3) and b.dtype == np.uint8
    for i in range(109):
        x, y, k = i * 97 % w, i * 31 % 48, i % 3
        total = sum(
            int(a[j, col, 2 - k]) * wy * wx
            for j, wy in mix(height, 48, y)
            for col, wx in mix(width, w, x)
        )
        assert int(b[y, x, k]) == math.floor(total + Fraction(1, 2))
    t = tensor(image)
    assert t.shape == (1, 3, 48, max(320, w)) and t.dtype == np.float32
    assert not t[:, :, :, w:].any()
    assert np.array_equal(
        t[0, :, :, :w], (b.transpose(2, 0, 1).astype(np.float32) / 255 - 0.5) / 0.5
    )


def test_exact_half_and_limits():
    a = np.zeros((96, 2, 3), dtype=np.uint8)
    a[:, 1] = [1, 3, 255]
    assert (resize_bgr(Image.fromarray(a)) == [128, 2, 1]).all()
    with pytest.raises(ValueError, match="aspect"):
        resize_bgr(Image.new("RGB", (86, 1)))
    with pytest.raises(ValueError, match="RGB"):
        resize_bgr(Image.new("L", (40, 40)))
    with pytest.raises(ValueError, match="resize"):
        SeparatorReader(".", resize="automatic")
