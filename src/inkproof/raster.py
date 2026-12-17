"""Small deterministic typesetter and a single-render comparison baseline."""

from __future__ import annotations

from functools import lru_cache
from math import sqrt
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).with_name("assets")
FACES = ("Tinos", "Arimo", "Tinos-Bold", "Cousine", "IBMPlexSans", "IBMPlexMono", "SourceSerif4")


@lru_cache(maxsize=32)
def font(name: str, size: int = 72) -> ImageFont.FreeTypeFont:
    if name not in FACES:
        raise ValueError("Unknown reconstruction face")
    return ImageFont.truetype(
        str(ASSETS / (name + ".ttf")), size, layout_engine=ImageFont.Layout.BASIC
    )


def bounds(mask: np.ndarray):
    """Tight integer support [left, top, right, bottom)."""
    ys, xs = np.nonzero(mask)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1) if xs.size else None


@lru_cache(maxsize=2048)
def typeset(text: str, face: str) -> np.ndarray:
    """Return antialiased ink strength in [0,1], without empty margins."""
    if len(text) > 128:
        raise ValueError("Split long lines into fields of at most 128 characters")
    if not text.strip():
        return np.zeros((1, 1), np.float32)
    f = font(face)
    x0, y0, x1, y1 = f.getbbox(text)
    image = Image.new("L", (max(1, x1 - x0), max(1, y1 - y0)))
    ImageDraw.Draw(image).text((-x0, -y0), text, font=f, fill=255)
    a = np.asarray(image, np.float32) / 255.0
    bound = bounds(a > 0.45)
    if bound is None:
        return np.zeros((1, 1), np.float32)
    x_left, t, r, b = bound
    return a[t:b, x_left:r].copy()


def stretch(ink: np.ndarray, w: int, h: int) -> np.ndarray:
    mode = cv2.INTER_AREA if ink.shape[1] >= w and ink.shape[0] >= h else cv2.INTER_LINEAR
    return cv2.resize(ink, (w, h), interpolation=mode)


def normalize(gray: np.ndarray):
    """Photometric scale set from the source, independent of the offered text."""
    hist = np.bincount(gray.ravel(), minlength=256).cumsum()
    dark, paper = np.searchsorted(hist, (max(1, gray.size * 0.035), max(1, gray.size * 0.92)))
    if paper - dark < 32:
        dark = min(dark, np.searchsorted(hist, max(1, gray.size * 0.003)))
    ink = (float(paper) - gray.astype(np.float32)) / max(float(paper - dark), 1)
    return np.clip(ink, 0, 1), int(paper), int(dark)


def scan(ink: np.ndarray, sigma: float, gain: float = 1.0) -> np.ndarray:
    if sigma > 0.05:
        ink = cv2.GaussianBlur(ink, (0, 0), sigma, borderType=cv2.BORDER_CONSTANT)
    return np.clip(ink * gain, 0, 1)


def render_word(text, face, shape, box, sigma=0.42, gain=1.0):
    ink = np.zeros(shape, np.float32)
    if text and box:
        x0, y0, x1, y1 = box
        ink[y0:y1, x0:x1] = stretch(typeset(text, face), x1 - x0, y1 - y0)
    return scan(ink, sigma, gain)


def discrepancy(ink, render):
    """Absolute image distances, plus a Chamfer / overlap proxy."""
    a = (ink >= 0.5).astype(np.uint8)
    b = (render >= 0.5).astype(np.uint8)
    intersection = np.sum(a & b)
    union = np.sum(a | b)
    jaccard = 1 - float(intersection / max(1, union))
    if not a.any() or not b.any():
        chamfer = float(not np.array_equal(a, b))
    else:
        dist_a = cv2.distanceTransform(1 - a, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        dist_b = cv2.distanceTransform(1 - b, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        chamfer = float(
            (dist_a[b > 0].mean() + dist_b[a > 0].mean())
            / (2 * sqrt(a.shape[0] ** 2 + a.shape[1] ** 2))
        )
    return {
        "residual": float(((ink - render) ** 2).sum() / max(1, float((ink**2).sum()))),
        "jaccard": jaccard,
        "chamfer": chamfer,
        "overlap_chamfer": (jaccard + chamfer) / 2,
    }
