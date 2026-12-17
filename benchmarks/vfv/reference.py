"""Exact publisher word scoring, evaluated on a pre-rasterized word crop."""

from __future__ import annotations

import ast
import hashlib
import math
from types import ModuleType

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REV = "df7f404630f8dc68855c4e5285a873ddca7cb4d5"
FILES = {
    "LICENSE": "2afec08f13cd29dc5b9a8572520ea44ee42488d47c837854b632bc8fc05a0f48",
    "vfv/algorithms.py": "89abc2840e4d8c4da23e7e07ab7920ff6d41cee9131cb04163c6460400c586fa",
    "vfv/words.py": "4db08765af329b74f30e63c15d66250a98907eff0de7d3c508fe17f2ac073f03",
    "vfv/viewer.py": "0a7c4e23e7ae08a9c8618f4aeb38b6bd1c347f2d4a2f502e30a12ee9f756df5f",
}
FACES = (
    "Tinos",
    "Arimo",
    "Tinos-Bold",
    "Cousine",
    "IBMPlexSans",
    "IBMPlexMono",
    "SourceSerif4",
)
CLASSES = ["WordImage", "WordImageCleaner", "WordImageRenderer", "WordPairProcessor"]


def publisher(root, fonts):
    source = {}
    for key, expected in FILES.items():
        blob = (root / key).read_bytes()
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError(f"Changed source file: {key}")
        source[key] = blob
    # Denoising, font search and similarity calculations are executed verbatim.
    # Do not run the unrelated setup, config, dotenv, plotting or PDF adapters.
    ns = ModuleType("publisher_vfv")
    alg = source["vfv/algorithms.py"]
    exec(compile(alg, "vfv/algorithms.py", "exec"), ns.__dict__)
    ns.Image = Image
    ns.ImageDraw = ImageDraw
    ns.ImageFont = ImageFont
    ns.TYPEFACE_PATHS = {name: str(fonts / f"{name}.ttf") for name in FACES}
    src = ast.parse(source["vfv/words.py"])
    src.body = [c for c in src.body if isinstance(c, ast.ClassDef) and c.name in CLASSES]
    if [c.name for c in src.body] != CLASSES:
        raise ValueError("Unexpected VFV source")
    exec(compile(src, "vfv/words.py", "exec"), ns.__dict__)
    return ns


class Input:
    def __init__(self, crop, text):
        self.crop = crop
        self.text = text

    def get_page(self, n):
        assert n == 1
        return self

    def get_word(self, index):
        assert index == 0
        return self

    def get_content(self):
        return self.text

    def get_word_image(self, page, index):
        assert page == 1 and index == 0
        return self.crop

    def get_bounding_box(self):
        return [0, 0, self.crop.shape[1], self.crop.shape[0]]


def score(processor, crop, text, denoise=True):
    args = Input(crop, text)
    with np.errstate(invalid="ignore"):
        wp = processor(
            args,
            args,
            1,
            0,
            denoise=denoise,
            font_params=None,
            edge_map_method="sobel",
            debug=False,
        )
        wp.compute_similarity_scores()
    scores = wp.get_similarity_scores()
    quality = (scores["chamfer_similarity"] + scores["jaccard_similarity"]) / 2
    record = dict(
        anomaly=1 - quality,
        export_anomaly=1 - wp.get_mean_similarity_score(),
        metrics=scores,
        fit=wp.font_params,
        empty=not bool(np.any(wp.extracted_image == 0)),
    )
    if not all(math.isfinite(v) for v in scores.values()):
        raise ValueError("Nonfinite VFV score")
    return record
