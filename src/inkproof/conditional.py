"""Score separator positions from a pinned PP-OCRv6 crop and its digit count.

Each slot sums the original probabilities of all CTC paths spelling n ASCII
digits, with no mark (slot zero) or one of , . · after digit k (slot k).
All frames count. No candidate digits, alignments, or mark priors are supplied.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import platform
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import PIL
from PIL import Image

DIGITS = "0123456789"
MARKS = ",.·"
MODEL = "PP-OCRv6_rec_small.onnx"
# Same RapidAI v3.10.0 artifact as benchmarks/extractors/fetch_models.py.
MODEL_SHA256 = "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"


def _check_count(n_digits):
    if type(n_digits) is not int or not 2 <= n_digits <= 6:
        raise ValueError("Expected an integer digit count from 2 to 6")


@lru_cache(maxsize=1)
def _columns(alphabet):
    if not alphabet or alphabet[0] != "" or any(alphabet.count(c) != 1 for c in DIGITS + MARKS):
        raise ValueError("Expected blank 0 and a unique token for each ASCII digit and mark")
    return (0, *(alphabet.index(c) for c in DIGITS + MARKS))


@lru_cache(maxsize=5)
def _grammar(n):
    """Share the plain digit prefixes. Branch once after each internal digit."""
    # Node zero accepts the empty prefix. Nodes 1..n count digits with no mark.
    digits, marks, finals = list(range(1, n + 1)), [], [n]
    for k in range(1, n):
        # Mark node follows plain prefix k. Each digit node follows node i-1.
        mark = finals[-1] + 1
        marks.append(mark)
        finals.append(mark + n - k)
        digits.extend(range(mark + 1, finals[-1] + 1))
    return np.array(digits), np.array(marks), np.array(finals)


def _exact_log_masses(probabilities, digits, marks, finals):
    """Resolve possible roundoff ties by redoing the same sums with integers.

    Every model probability is a binary float. The largest denominator within
    a frame is common to all its entries, and to every path at this step.
    """
    alpha = np.zeros((finals[-1] + 1, probabilities.shape[1]), dtype=object)
    alpha[0, 0] = 1
    denominator = 1
    end = 1 + len(DIGITS)
    for row in probabilities:
        ratios = [float(p).as_integer_ratio() for p in row]
        scale = max(d for _, d in ratios)
        denominator *= scale
        weights = np.array([a * (scale // d) for a, d in ratios], dtype=object)
        total = alpha.sum(axis=1)
        incoming = alpha.copy()
        incoming[:, 0] = total
        incoming[digits, 1:end] += total[digits - 1, None] - alpha[digits - 1, 1:end]
        incoming[marks, end:] += total[1 : len(finals), None]
        alpha = incoming * weights

    def to_log(mass):
        if not mass:
            return -math.inf
        # Scale before float conversion even if the ratio would underflow.
        shift = denominator.bit_length() - mass.bit_length()
        if shift < 2:
            return math.log1p((mass - denominator) / denominator)
        return math.log((mass << shift) / denominator) - shift * math.log(2)

    return np.array([to_log(mass) for mass in alpha[finals].sum(axis=1)])


def slot_log_masses(frames: np.ndarray, alphabet, n_digits: int) -> np.ndarray:
    """Return unnormalized natural log masses in slot order, using -inf for zero."""
    _check_count(n_digits)
    if (
        frames.ndim != 2
        or not len(frames)
        or frames.shape[1] != len(alphabet)
        or not np.isfinite(frames).all()
        or frames.min() < 0
        or frames.max() > 1
        or not np.allclose(frames.sum(axis=1, dtype=np.float64), 1, atol=2e-4, rtol=0)
    ):
        raise ValueError("Expected complete CTC probability distributions")
    # Ignore disallowed paths without renormalizing the remaining columns.
    columns = _columns(tuple(alphabet))
    probabilities = frames[:, columns].astype(np.float64)
    with np.errstate(divide="ignore"):
        logp = np.log(probabilities)

    digits, marks, finals = _grammar(n_digits)
    # alpha[i,c] sums paths at grammar node i whose last FRAME emitted c.
    # Columns are blank, ten digits, three marks. A blank ends a repeat run.
    alpha = np.full((finals[-1] + 1, len(columns)), -np.inf)
    alpha[0, 0] = 0.0
    end = 1 + len(DIGITS)
    for row in logp:
        left = np.logaddexp.accumulate(alpha, axis=1)
        right = np.logaddexp.accumulate(alpha[:, ::-1], axis=1)[:, ::-1]
        # For a new digit c sum all *other* previous labels, including blank.
        # Subtracting the dominant label from a total could lose tiny paths.
        other = np.logaddexp(left[:, : end - 1], right[:, 2 : end + 1])

        incoming = alpha.copy()  # Same nonblank repeated at the same node.
        incoming[:, 0] = left[:, -1]  # Blank after any previous label.
        incoming[digits, 1:end] = np.logaddexp(alpha[digits, 1:end], other[digits - 1])
        # Every predecessor of a new mark ends in a digit or blank.
        incoming[marks, end:] = np.logaddexp(alpha[marks, end:], left[1:n_digits, -1, None])
        alpha = incoming + row
    masses = np.logaddexp.reduce(alpha[finals], axis=1)
    second, first = np.sort(masses)[-2:]
    # This guard only selects the arithmetic. It never declares a tie.
    if math.isfinite(second) and math.isclose(first, second, rel_tol=1e-10, abs_tol=1e-12):
        return _exact_log_masses(probabilities, digits, marks, finals)
    return masses


def summarize(log_masses) -> dict:
    """Condition on grammar membership. Entropy is in nats. Exact ties abstain."""
    values = [float(x) for x in log_masses]
    _check_count(len(values))
    if any(x != -math.inf and not math.isfinite(x) for x in values):
        raise ValueError("Expected finite log mass or negative infinity")
    encoded = [x if math.isfinite(x) else None for x in values]
    best = max(values)
    if best == -math.inf:
        return {"slot": None, "log_mass": encoded, "top_mass": None, "entropy": None}
    weights = [math.exp(x - best) for x in values]
    total = math.fsum(weights)
    posterior = [w / total for w in weights]
    return {
        "slot": values.index(best) if values.count(best) == 1 else None,
        "log_mass": encoded,
        "top_mass": 1.0 / total,
        "entropy": math.fsum(-p * math.log(p) for p in posterior if p),
    }


def greedy(frames, alphabet):
    """Native greedy CTC diagnostic matching benchmarks/extractors/recognize.py."""
    indices = np.argmax(frames, axis=1)
    keep = (indices != 0) & np.r_[True, indices[1:] != indices[:-1]]
    text = "".join(alphabet[i] for i in indices[keep])
    scores = [round(float(x), 5) for x in frames.max(axis=1)[keep]]
    confidence = float(np.mean(scores).round(5)) if scores else 0.0
    return {"text": text, "confidence": confidence, "glyph_scores": scores}


class PPReader:
    """One unmodified PP-OCRv6 small inference per crop, serving both decoders."""

    def __init__(self, models: Path):
        model = models / MODEL
        if not model.is_file() or sha256(model.read_bytes()).hexdigest() != MODEL_SHA256:
            raise RuntimeError(f"Missing or unverified {MODEL}")

        import cv2
        import onnxruntime as ort

        self.cv2 = cv2
        cv2.setNumThreads(1)
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.net = ort.InferenceSession(
            str(model), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input = self.net.get_inputs()[0].name
        chars = self.net.get_modelmeta().custom_metadata_map["character"].split("\n")
        self.alphabet = ("", *chars, " ")
        if len(self.alphabet) != self.net.get_outputs()[0].shape[-1]:
            raise RuntimeError("Model alphabet does not match its output shape")
        _columns(self.alphabet)
        self.settings = {
            "model": MODEL,
            "model_sha256": MODEL_SHA256,
            "version": f"PP-OCRv6 small (RapidAI v3.10.0), ONNX Runtime {ort.__version__}",
            "providers": self.net.get_providers(),
            "execution": "CPU, one thread, batch 1",
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "pillow": PIL.__version__,
            "preprocess": "RGB on white, BGR linear resize to 48 high, float32 [-1,1], "
            "zero pad right to at least 320 wide",
            "decoder": "float64 log CTC, integer recheck for close scores, "
            "all frames, blank 0, ASCII digits, zero or one internal mark, "
            "strict argmax, entropy in nats",
            "greedy": "all classes, merge repeats then remove blanks, 5-decimal scores",
            "marks": MARKS,
        }

    def infer(self, crop: Image.Image) -> np.ndarray:
        width = math.ceil(48 * crop.width / crop.height)
        if width > 4096:
            raise ValueError("Crop aspect ratio exceeds 4096:48")
        pixels = np.asarray(crop)[:, :, ::-1]
        resized = self.cv2.resize(pixels, (width, 48), interpolation=self.cv2.INTER_LINEAR)
        tensor = np.zeros((1, 3, 48, max(320, width)), dtype=np.float32)
        tensor[0, :, :, :width] = (resized.transpose(2, 0, 1).astype(np.float32) / 255 - 0.5) / 0.5
        return self.net.run(None, {self.input: tensor})[0][0]

    def read(self, crop: Image.Image, n_digits: int) -> dict:
        frames = self.infer(crop)
        masses = slot_log_masses(frames, self.alphabet, n_digits)
        return {
            **summarize(masses),
            "greedy": greedy(frames, self.alphabet),
            "frames": len(frames),
            "settings": self.settings,
        }


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def catalog(inputs: Path):
    """Allow only identifiers, relative crop paths and digit counts."""
    root = inputs.parent.resolve()
    seen = set()
    jobs = []
    with inputs.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line, object_pairs_hook=_unique_keys)
            if not isinstance(row, dict) or set(row) != {"id", "image", "n_digits"}:
                raise ValueError("Expected only id, image and n_digits")
            key = row["id"]
            if not isinstance(key, str) or not key or key in seen:
                raise ValueError("Expected unique nonempty string ids")
            seen.add(key)
            _check_count(row["n_digits"])
            if not isinstance(row["image"], str) or Path(row["image"]).is_absolute():
                raise ValueError("Expected a relative image path")
            path = (root / row["image"]).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError("Expected a crop inside the catalog directory")
            jobs.append((key, path, row["n_digits"]))
    if not jobs:
        raise ValueError("Empty catalog")
    return jobs


def load_crop(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > 40_000_000:
            raise ValueError("Image exceeds 40 megapixels")
        rgb = Image.new("RGB", image.size, "white")
        rgba = image.convert("RGBA")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
    return rgb


def score(models: Path, inputs: Path, out: Path):
    if out.exists():
        raise FileExistsError(out)
    jobs = catalog(inputs)
    reader = PPReader(models)
    # Publish only a complete ledger, without replacing an existing result.
    with NamedTemporaryFile("w", dir=out.parent, encoding="utf-8") as stream:
        for key, path, n_digits in jobs:
            data = path.read_bytes()
            result = reader.read(load_crop(data), n_digits)
            row = {"id": key, "n_digits": n_digits, "image_sha256": sha256(data).hexdigest()}
            stream.write(json.dumps({**row, **result}, ensure_ascii=False, allow_nan=False) + "\n")
        stream.flush()
        os.link(stream.name, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    score(**vars(parser.parse_args()))
