"""Exploratory, development-only control for nuisance motion in a two-glyph test.

Run from the repository root with the project dependencies. Write CSV to stdout.
"""

from __future__ import annotations

import csv
import sys
from itertools import product
from pathlib import Path

import numpy as np
from PIL import ImageFont
from scipy.ndimage import gaussian_filter, shift, zoom

PAIRS = "08 06 09 17 23 38 35 56 69 68 89".split()
DEV = ("Barlow-Medium", "CrimsonText", "Inconsolata", "Lato", "Lora")
BANK = ("Arimo", "Cousine", "IBMPlexMono", "IBMPlexSans", "SourceSerif4", "Tinos", "Tinos-Bold")
METHODS = ("fixed", "project_xy", "project_all", "shared_grid", "separate_grid")
GRID = tuple(product((-1.5, -0.75, 0.0, 0.75, 1.5), repeat=2))


def glyphs(path: Path) -> np.ndarray:
    font = ImageFont.truetype(str(path), 100, layout_engine=ImageFont.Layout.BASIC)
    rasters = []
    for digit in "0123456789":
        mask = font.getmask(digit, mode="L")
        raw = np.asarray(mask, dtype=np.float64).reshape(mask.size[::-1]) / 255
        y, x = np.nonzero(raw)
        ink = raw[y.min() : y.max() + 1, x.min() : x.max() + 1]
        # Integrate over a 4x4 subpixel grid for a common ink height of 17 pixels.
        ink = zoom(ink, 68 / ink.shape[0], order=1)
        top, left = ((96 - s) // 2 for s in ink.shape)
        canvas = np.zeros((96, 96))
        canvas[top : top + ink.shape[0], left : left + ink.shape[1]] = ink
        rasters.append(canvas.reshape(24, 4, 24, 4).mean((1, 3)))
    return np.stack(rasters)


def blur(rasters: np.ndarray, sigma: float) -> np.ndarray:
    return gaussian_filter(rasters, (0, sigma, sigma))


def translate(rasters: np.ndarray) -> np.ndarray:
    return np.stack([shift(rasters, (0, dy, dx), order=1) for dy, dx in GRID])


def project(v: np.ndarray, basis: list[np.ndarray]) -> np.ndarray:
    matrix = np.stack([component.ravel() for component in basis], axis=1)
    coef = np.linalg.lstsq(matrix, v.ravel(), rcond=None)[0]
    return v - (matrix @ coef).reshape(v.shape)


def contrast(x: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Positive scores favor b. Last two dimensions are spatial."""
    return np.sum((x - a) ** 2 - (x - b) ** 2, axis=(-2, -1))


def metrics(scans: np.ndarray, hypotheses: np.ndarray) -> np.ndarray:
    """The same ordered observations and candidate grid go to all methods."""
    a, b = hypotheses[:, 0], hypotheses[:, 1]
    midpoint = (a + b) / 2
    center = GRID.index((0.0, 0.0))
    m = midpoint[center]
    v = b[center] - a[center]
    xy = list(np.gradient(m))
    others = [m, gaussian_filter(m, 0.9) - m]
    residual = scans - m

    def gain(direction: np.ndarray) -> np.ndarray:
        return 2 * np.sum(residual * direction, axis=(-2, -1))

    def distances(reference: np.ndarray) -> np.ndarray:
        return ((scans[:, None] - reference[None]) ** 2).sum(axis=(-2, -1))

    direct = contrast(scans, a[center], b[center])
    np.testing.assert_allclose(gain(v), direct, atol=1e-10)
    common = np.argmin(distances(midpoint), axis=1)
    return np.stack(
        [
            direct,
            gain(project(v, xy)),
            gain(project(v, xy + others)),
            contrast(scans, a[common], b[common]),
            distances(a).min(axis=1) - distances(b).min(axis=1),
        ],
        axis=1,
    )


def observations(source: np.ndarray, rng: np.random.Generator):
    # Reuse a source crop across competing readings, including competing pairs.
    scans, conditions = [], []
    for sigma in (0.5, 1.1):
        shifted = translate(blur(source, sigma))
        for radius in (0.0, 0.75, 1.5):
            for i, (dy, dx) in enumerate(GRID):
                if {abs(dy), abs(dx)} <= {0, radius} and max(abs(dy), abs(dx)) == radius:
                    scan = 0.94 * shifted[i] + rng.normal(0, 0.025, shifted[i].shape)
                    scans.append(np.clip(scan, 0, 1))
                    conditions.append((sigma, radius))
    return np.stack(scans), np.asarray(conditions)


def run(root: Path, writer: csv.writer) -> None:
    bank = np.stack([glyphs(root / "src/inkproof/assets" / f"{f}.ttf") for f in BANK])
    bank_grid = np.stack([translate(blur(font, 0.5)) for font in bank])
    rng = np.random.default_rng(46021)
    writer.writerow(("family", "template", "sigma", "shift", "trials", *METHODS))
    for name in DEV:
        source = glyphs(root / "benchmarks/fonts/dev" / f"{name}.ttf")
        oracle = translate(blur(source, 0.5))
        scans, conditions = observations(source, rng)
        distance = ((source[None] - bank) ** 2).sum(axis=(-2, -1))
        for template in ("oracle", "bank"):
            mistakes = []
            for pair in PAIRS:
                digits = [int(x) for x in pair]
                anchors = [x for x in range(10) if x not in digits]
                winner = np.argmin(distance[:, anchors].sum(axis=1))
                reference = oracle if template == "oracle" else bank_grid[winner]
                crops = scans[:, digits].reshape(-1, 24, 24)
                values = metrics(crops, reference[:, digits])
                reversed_values = metrics(crops, reference[:, digits[::-1]])
                np.testing.assert_allclose(values, -reversed_values, atol=1e-10)
                directions = np.tile([-1, 1], len(scans))
                failures = values * directions[:, None] <= 0
                mistakes.append(failures.reshape(len(scans), 2, len(METHODS)))
            counts = np.concatenate(mistakes, axis=1)
            for sigma, radius in np.unique(conditions, axis=0):
                sample = counts[np.all(conditions == [sigma, radius], axis=1)]
                writer.writerow(
                    (
                        name,
                        template,
                        sigma,
                        radius,
                        len(sample) * sample.shape[1],
                        *sample.sum((0, 1)),
                    )
                )


if __name__ == "__main__":
    run(
        Path(sys.argv[1] if len(sys.argv) > 1 else "."), csv.writer(sys.stdout, lineterminator="\n")
    )
