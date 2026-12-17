"""Score fixed image regions with pixel-only OCR. One JSON record per page."""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import subprocess
from pathlib import Path
from time import perf_counter

from fetch_models import FILES, digest, verify
from PIL import Image, ImageOps


class PPRecognizer:
    """PP-OCRv6 small ONNX model, single-crop RapidOCR preprocessing and decoding."""

    def __init__(self, models: Path):
        import cv2
        import numpy as np
        import onnxruntime as ort

        self.cv2, self.np = cv2, np
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.net = ort.InferenceSession(
            str(models / "PP-OCRv6_rec_small.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.input = self.net.get_inputs()[0].name
        chars = self.net.get_modelmeta().custom_metadata_map["character"].split("\n")
        self.alphabet = ["", *chars, " "]
        if len(self.alphabet) != self.net.get_outputs()[0].shape[-1]:
            raise RuntimeError("Model alphabet does not match its output shape")
        self.version = f"PP-OCRv6 small (RapidAI v3.10.0), ONNX Runtime {ort.__version__}"
        self.options = {
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "execution": "CPU, one thread, batch 1",
            "decoder": "greedy CTC, no thresholds or lexicon",
        }

    def read(self, crop: Image.Image) -> dict:
        np = self.np
        width = math.ceil(48 * crop.width / crop.height)
        if width > 4096:
            raise ValueError("Crop aspect ratio exceeds 4096:48")
        pixels = np.asarray(crop)[:, :, ::-1]
        resized = self.cv2.resize(pixels, (width, 48), interpolation=self.cv2.INTER_LINEAR)
        tensor = np.zeros((1, 3, 48, max(320, width)), dtype=np.float32)
        tensor[0, :, :, :width] = (resized.transpose(2, 0, 1).astype(np.float32) / 255 - 0.5) / 0.5
        outputs = self.net.run(None, {self.input: tensor})[0][0]
        indices = np.argmax(outputs, axis=1)
        keep = (indices != 0) & np.r_[True, indices[1:] != indices[:-1]]
        text = "".join(self.alphabet[i] for i in indices[keep])
        scores = [round(float(x), 5) for x in outputs.max(axis=1)[keep]]
        confidence = float(np.mean(scores).round(5)) if scores else 0.0
        return {"text": text, "confidence": confidence, "glyph_scores": scores}

    def close(self):
        self.net = None


class Tesseract:
    def __init__(self, models: Path):
        self.proc = subprocess.Popen(
            [
                "node",
                str(Path(__file__).with_name("tesseract.cjs")),
                str(models.resolve()),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        metadata = self._reply()
        self.version = f"Tesseract {metadata['version']} (tesseract.js-core v7.0.0)"
        self.options = {
            "node": metadata["node"],
            "model": "tessdata_best eng",
            "engine": "LSTM only, single-line PSM 7",
            "crop": "minimum 48 px height, bicubic upsample, 10 px white border",
        }

    def _reply(self):
        response = self.proc.stdout.readline()
        if not response:
            raise RuntimeError(f"Tesseract worker stopped (status {self.proc.wait()})")
        return json.loads(response)

    def read(self, crop: Image.Image, page: bool = False) -> dict:
        if not page:
            if crop.height < 48:
                width = round(48 * crop.width / crop.height)
                if width > 4096:
                    raise ValueError("Crop aspect ratio exceeds 4096:48")
                crop = crop.resize((width, 48), Image.Resampling.BICUBIC)
            crop = ImageOps.expand(crop, 10, "white")
        buf = io.BytesIO()
        crop.save(buf, format="PNG", compress_level=1)
        request = {
            "png": base64.b64encode(buf.getvalue()).decode("ascii"),
            "page": page,
        }
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()
        return self._reply()

    def close(self):
        self.proc.stdin.close()
        self.proc.stdout.close()
        if self.proc.wait() != 0:
            raise RuntimeError("Tesseract worker failed")


def read_record(record: dict, root: Path) -> tuple:
    """Reject annotations so recognition inputs can be published and audited."""
    if set(record) - {"id", "image", "family", "words", "sha256"}:
        raise ValueError("Use a coordinate-only manifest containing id, image and words")
    page_id = record["id"]
    path = (root / record["image"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Image must be inside the manifest directory")
    checksum = digest(path)
    if "sha256" in record and record["sha256"] != checksum:
        raise ValueError(f"Image hash mismatch on {page_id}")
    with Image.open(path) as im:
        if im.width * im.height > 40_000_000:
            raise ValueError("Page exceeds 40 megapixels")
        rgb = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
    fields = []
    seen = set()
    for word in record["words"]:
        if set(word) != {"id", "box"}:
            raise ValueError("Words must contain only id and box, never the transcription")
        word_id = word["id"]
        x0, y0, x1, y1 = box = word["box"]
        if word_id in seen:
            raise ValueError(f"Duplicate field id {word_id} on {page_id}")
        seen.add(word_id)
        if not (
            all(type(v) is int for v in box)
            and 0 <= x0 < x1 <= rgb.width
            and 0 <= y0 < y1 <= rgb.height
        ):
            raise ValueError(f"Invalid box for {word_id} on {page_id}")
        fields.append((word_id, box))
    return page_id, checksum, rgb, fields


def run(args):
    verify(args.models, args.engine)
    start = perf_counter()
    reader = {"ppocr": PPRecognizer, "tesseract": Tesseract}[args.engine](args.models)
    load_seconds = perf_counter() - start
    try:
        seen = set()
        with args.pages.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                page_id, checksum, rgb, fields = read_record(json.loads(line), args.pages.parent)
                if page_id in seen:
                    raise ValueError(f"Duplicate page id {page_id}")
                seen.add(page_id)
                start = perf_counter()
                words = [{"id": field_id, **reader.read(rgb.crop(box))} for field_id, box in fields]
                result = {
                    "id": page_id,
                    "sha256": checksum,
                    "engine": args.engine,
                    "version": reader.version,
                    "options": reader.options,
                    "load_seconds": round(load_seconds, 6),
                    "seconds": round(perf_counter() - start, 6),
                    "words": words,
                }
                if args.full_page:
                    start = perf_counter()
                    result["full_page"] = reader.read(rgb, page=True)
                    result["full_page"]["seconds"] = round(perf_counter() - start, 6)
                print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
    finally:
        reader.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=FILES)
    parser.add_argument("models", type=Path)
    parser.add_argument("pages", type=Path)
    parser.add_argument(
        "--full-page",
        action="store_true",
        help="Also return full-page Tesseract PSM 3 text and TSV",
    )
    args = parser.parse_args()
    if args.full_page and args.engine != "tesseract":
        parser.error("--full-page is available only for tesseract")
    run(args)
