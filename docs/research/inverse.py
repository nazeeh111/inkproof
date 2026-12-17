"""Development control for a differentiable, bounded inverse-imaging model.

Run with python docs/research/inverse.py from the repository root.
The data generator and the continuous estimator use different interpolants.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, shift
from translation import BANK, DEV, PAIRS, blur, glyphs, metrics, translate

F = np.fft.fftfreq(24)
FY, FX = np.meshgrid(F, F, indexing="ij")
BASIS = np.stack(
    [-2j * np.pi * FY, -2j * np.pi * FX, -2 * np.pi**2 * (FY**2 + FX**2), np.ones_like(FY)]
)
LIMITS = np.array([[-1.8, 1.8], [-1.8, 1.8], [0.12, 2.25], [np.log(0.55), np.log(1.35)]])
N = 16


def forward(spectrum, params):
    """Fourier shift, isotropic Gaussian variance and log ink gain."""
    return spectrum * np.exp(np.einsum("nd,dhw->nhw", params, BASIS))


def fit(reference, observed, size):
    """Levenberg-style damped Gauss–Newton steps with bounded latents.

    The spectral loss uses the entire complex residual, including the
    Nyquist component. A real-valued crop is never synthesized for scoring.
    """
    z = np.tile([0.0, 0.0, 0.25, 0.0], (len(observed), 1))
    for _ in range(10):
        image = forward(reference, z)
        residual = image - observed
        jac = image[:, None] * BASIS[None, :size]
        gradient = np.einsum("ndij,nij->nd", jac.conj(), residual).real
        metric = np.einsum("ndij,nkij->ndk", jac.conj(), jac).real
        metric += (
            0.02 * np.eye(size)[None] * np.maximum(1, metric.diagonal(axis1=1, axis2=2))[:, None, :]
        )
        step = np.linalg.solve(metric, gradient[..., None])[..., 0]
        old = loss(image, observed)
        for rate in (1.0, 0.35):
            candidate = z.copy()
            candidate[:, :size] -= rate * np.clip(step, -0.75, 0.75)
            candidate = np.clip(candidate, LIMITS[:, 0], LIMITS[:, 1])
            result = loss(forward(reference, candidate), observed)
            change = result < old
            z[change] = candidate[change]
            old[change] = result[change]
    return z


def loss(x, y):
    return (np.abs(x - y) ** 2).sum((-2, -1))


def check():
    rng = np.random.default_rng(1718)
    spec = np.fft.fft2(rng.random((1, 24, 24)), norm="ortho")
    params = np.array([[0.31, -0.79, 0.66, -0.07]])
    analytic = forward(spec, params)[0] * BASIS
    eps = 1.0e-6
    numerical = np.stack(
        [
            (forward(spec, params + step)[0] - forward(spec, params - step)[0]) / (2 * eps)
            for step in np.eye(4) * eps
        ]
    )
    e = float(np.abs(numerical - analytic).max())
    if e > 1.0e-7:
        raise AssertionError(e)
    return e


def generated(source, rng):
    rows = []
    for _ in range(N):
        # Share each scan across different rival pairs.
        gray = gaussian_filter(source, (0, *([rng.uniform(0.45, 1.3)] * 2)))
        raw = shift(gray, (0, *rng.uniform(-1.5, 1.5, 2)), order=1, mode="constant")
        rows.append(np.clip(rng.uniform(0.77, 1.15) * raw + rng.normal(0, 0.025, raw.shape), 0, 1))
    return np.array(rows)


def evaluate(scans, pair):
    grid = translate(blur(pair, 0.5))
    old = metrics(scans, grid)
    a, b = np.fft.fft2(pair, norm="ortho")
    observed = np.fft.fft2(scans, norm="ortho")

    def gap(p, q):
        return loss(forward(a, p), observed) - loss(forward(b, q), observed)

    midpoint = (a + b) / 2
    shared = fit(midpoint, observed, 2)
    full = fit(midpoint, observed, 4)
    return np.stack(
        [
            old[:, 0],
            old[:, 3],
            old[:, 4],
            gap(shared, shared),
            gap(full, full),
            gap(fit(a, observed, 4), fit(b, observed, 4)),
        ],
        axis=1,
    )


def run(root):
    bank = np.stack([glyphs(root / "src/inkproof/assets" / (name + ".ttf")) for name in BANK])
    rng = np.random.default_rng(43071)
    names = [
        "fixed",
        "grid_shared",
        "grid_separate",
        "continuous_xy",
        "continuous_full",
        "separate_full",
    ]
    result = {"gradient_max_abs_error": check(), "seed": 43071, "per_family": {}}
    total = np.zeros(len(names), int)
    for family in DEV:
        source = glyphs(root / "benchmarks/fonts/dev" / (family + ".ttf"))
        observed = generated(source, rng)
        d = ((bank - source) ** 2).sum(axis=(-2, -1))
        errors = np.zeros(len(names), int)
        for value in PAIRS:
            ids = list(map(int, value))
            anchors = [i for i in range(10) if i not in ids]
            face = np.argmin(d[:, anchors].sum(1))
            scores = evaluate(observed[:, ids].reshape(-1, 24, 24), bank[face, ids])
            errors += (scores * np.tile([-1, 1], N)[:, None] <= 0).sum(0)
        total += errors
        result["per_family"][family] = dict(zip(names, errors.tolist(), strict=True))
    result["pairs_per_family"] = len(PAIRS) * N * 2
    result["mistakes"] = dict(zip(names, total.tolist(), strict=True))
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(".")), indent=2))
