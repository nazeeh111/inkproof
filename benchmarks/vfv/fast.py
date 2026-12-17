"""Output-preserving pruning for Engqvist's fixed-crop word fitter."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import ImageFont


def _projection(src, matrix):
    """Projection similarity in batch, up to floating-point ordering.

    The publisher uses weighted 1-Wasserstein distance at unit-spaced
    bin indices. Its integral equals the sum of absolute CDF differences.
    White intensity is proportional to the count of background pixels.
    Integer partial sums keep both multiplications exact at these sizes.
    """

    def cumulative(a, axis):
        count = np.sum(~a, axis=axis, dtype=np.int64)
        return np.add.reduceat(count, np.arange(0, count.shape[1], 4), axis=1).cumsum(axis=1)

    total = np.zeros(len(matrix))
    for axis in (1, 2):
        x = cumulative(src[None], axis)
        y = cumulative(matrix, axis)
        diff = x * y[:, -1:] - y * x[:, -1:]
        distance = np.abs(diff).sum(1) / (x[0, -1] * y[:, -1])
        total += 1 / (1 + distance)
    return total / 2


def accelerate(vfv):
    """Return a processor with an upper-bound search and cached font handles."""

    @lru_cache(maxsize=512)
    def cache_font(name, size):
        return ImageFont.truetype(vfv.TYPEFACE_PATHS[name], size)

    class Renderer(vfv.WordImageRenderer):
        def _load_font(self):
            return cache_font(self.typeface, self.font_size)

    class Fast(vfv.WordPairProcessor):
        def _find_best_font_params(self):
            h, w = self.extracted_image.shape
            if h * w > 32768 or h < 2:
                return super()._find_best_font_params()
            start = max(1, h - 40)
            fonts = list(vfv.TYPEFACE_PATHS)
            # Negative fade thresholds always yield an all-white binary image.
            # This is the first tested candidate and has positive projection
            # similarity. Nonwhite-border variants score zero and can be dropped.
            best = (fonts[0], start, -2)
            white = np.full((h, w), 255, np.uint8)
            score = self._compute_similarity_for_variant
            best_score = np.mean(list(score(white).values()))
            # For a blank source only projection can be positive. White
            # attains its maximum and wins any tie by construction.
            if not np.any(self.extracted_image == 0):
                return {"typeface": best[0], "fontsize": best[1], "degradation_threshold": best[2]}
            best_index = -1
            params = []
            binary = []
            seen = {white.tobytes()}
            for face in fonts:
                for size in range(start, h, 2):
                    base = Renderer(self.word, w, h, size, face, 0, self.centroid).get_image()
                    # Positive degradation expands black support monotonically.
                    # A nonwhite border rejects every subsequent expansion.
                    if not self._has_white_border(base):
                        continue
                    for k in range(9):
                        variant = base if k == 0 else self._smudge(base, k)
                        if k and not self._has_white_border(variant):
                            break
                        key = variant.tobytes()
                        if key in seen:
                            continue
                        seen.add(key)
                        binary.append(variant)
                        params.append((face, size, k))
            self.candidates = len(params)
            self.searched = 0
            if params:
                # Use the publisher's mass and Jaccard formulae, a batch
                # projection score, and 1 for both uncomputed similarities.
                # Include slack far above rounding of these small histograms.
                # Recompute every survivor with the original metric calls.
                src = self.extracted_image == 0
                hits = int(src.sum())
                matrix = np.stack(binary) == 0
                counts = matrix.sum((1, 2))
                inter = np.sum(matrix & src, axis=(1, 2))
                jaccard = inter / (hits + counts - inter)
                mass = np.minimum(hits, counts) / np.maximum(hits, counts)
                proj = _projection(src, matrix)
                bounds = (2 + proj + jaccard + mass) / 5
                hues = np.array([self._hu_moments(im) for im in binary])
                target = self._hu_moments(self.extracted_image)
                norms = np.linalg.norm(hues, axis=1) * np.linalg.norm(target)
                hue_scores = np.where(
                    norms > 0, (1 + (hues @ target) / np.where(norms > 0, norms, 1)) / 2, 0
                )
                bounds -= (1 - hue_scores) / 5
                for j in np.argsort(-bounds, kind="stable"):
                    if bounds[j] + 1e-6 < best_score:
                        break
                    candidate = np.mean(list(score(binary[j]).values()))
                    self.searched += 1
                    if candidate > best_score or candidate == best_score and j < best_index:
                        best = params[j]
                        best_index = j
                        best_score = candidate
            return {"typeface": best[0], "fontsize": best[1], "degradation_threshold": best[2]}

    return Fast
