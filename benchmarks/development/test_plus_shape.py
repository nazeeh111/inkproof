"""Pure shape controls with odd and even pixel widths."""

import numpy as np

try:
    from inkproof.segments import plus_shape
except ImportError:
    from plus_shape import plus_shape


def test_short_plus_and_tall_strokes():
    for size in [7, 8, 10, 11, 13, 16]:
        crop = np.zeros((size, size), np.float32)
        mid = size // 2
        crop[:, mid - 1 : mid + 1] = 1
        crop[mid - 1 : mid + 1, :] = 1
        assert plus_shape(crop, round(size * 1.55))
        assert plus_shape(crop[:, ::-1], round(size * 1.55))
        assert not plus_shape(crop, size)
        missing = crop.copy()
        missing[:, : mid - 1] = 0
        missing[:, mid + 1 :] = 0
        assert not plus_shape(missing, round(size * 1.55))
        assert not plus_shape(np.ones_like(crop), round(size * 1.55))
