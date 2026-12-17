"""Portable reports and append-only human review events."""

from __future__ import annotations

import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from . import source as media
from .comparison import Pair, compare
from .witness import replay


def image_url(gray):
    buf = io.BytesIO()
    Image.fromarray(gray).save(buf, format="PNG", compress_level=3)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def canonical(value):
    """Stable encoding for provenance hashes, independent of Python dictionary order."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _reconstruction(url, width, height):
    if not isinstance(url, str) or not url.startswith("data:image/png;base64,"):
        raise ValueError("Missing reconstruction PNG")
    try:
        with Image.open(
            io.BytesIO(base64.b64decode(url.split(",", 1)[1], validate=True)), formats=["PNG"]
        ) as image:
            if image.size != (width, height) or image.mode != "L" or width * height > 1_000_000:
                raise ValueError("Reconstruction must be an original-size grayscale crop")
            return np.asarray(image).copy()
    except OSError as exc:
        raise ValueError("Bad reconstruction PNG") from exc


def _journal(report):
    active = []
    redo = []
    keys = {
        (page["page"], word["id"]): word["text"]
        for page in report["pages"]
        for word in page["words"]
    }
    for event in report.get("reviews", []):
        action = event["action"]
        if action == "undo" and active:
            redo.append(active.pop())
        elif action == "redo" and redo:
            active.append(redo.pop())
        elif action in ("keep", "edit"):
            key = event["page"], event["id"]
            if (
                key not in keys
                or not isinstance(event.get("text"), str)
                or len(event["text"]) > 256
            ):
                raise ValueError("Invalid review target or literal")
            if action == "keep" and event["text"] != keys[key]:
                raise ValueError("A keep event cannot change the original text")
            active.append(event)
            redo.clear()
        else:
            raise ValueError("Invalid review history")
    return {(e["page"], e["id"]): e for e in active}, bool(active), bool(redo)


class Report(dict):
    """JSON-native, without implicit persistence or automatic corrections."""

    @classmethod
    def read(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != "inkproof.report/1":
            raise ValueError("Not an InkProof v1 report")
        return cls(data)

    @property
    def findings(self):
        return [item for page in self["pages"] for item in page["findings"]]

    def review(self, page: int, word_id: str, text: str | None = None):
        """Keep the original (None) or record a human-supplied replacement."""
        original = next(
            (
                w["text"]
                for p in self["pages"]
                if p["page"] == page
                for w in p["words"]
                if w["id"] == word_id
            ),
            None,
        )
        if original is None:
            raise ValueError("Unknown word")
        if text is not None and (not isinstance(text, str) or len(text) > 256):
            raise ValueError("Replacement must be a string of at most 256 characters")
        self["reviews"].append(
            {
                "action": "keep" if text is None else "edit",
                "page": page,
                "id": word_id,
                "text": original if text is None else text,
            }
        )

    def undo(self):
        if not _journal(self)[1]:
            raise ValueError("Nothing to undo")
        self["reviews"].append({"action": "undo"})

    def redo(self):
        if not _journal(self)[2]:
            raise ValueError("Nothing to redo")
        self["reviews"].append({"action": "redo"})

    def transcription(self):
        """Return fresh claims with human edits applied. Retain original page coordinates."""
        changes, _, _ = _journal(self)
        return {
            "pages": [
                {
                    "page": p["page"],
                    "size": p["size"],
                    "relations": p["relations"],
                    "coverage": p["coverage"],
                    "words": [
                        {**w, "text": changes.get((p["page"], w["id"]), w)["text"]}
                        for w in p["words"]
                    ],
                }
                for p in self["pages"]
            ]
        }

    def replay(self, source=None):
        """Check the original raster and every fixed-pair receipt without re-fitting."""
        if self.get("schema") != "inkproof.report/1":
            raise ValueError("Unknown report format")
        originals = {}
        if source is not None:
            originals_list, sha, _ = media.load(
                source, dpi=self["source"]["dpi"], pages=[p["page"] for p in self["pages"]]
            )
            if sha != self["source"]["sha256"]:
                raise ValueError("Source file digest mismatch")
            originals = {p.index: p.gray for p in originals_list}
        witnesses = 0
        for page in self["pages"]:
            if (
                digest({k: page[k] for k in ("page", "size", "words", "relations", "coverage")})
                != page["claims_sha256"]
            ):
                raise ValueError("Claim data digest mismatch")
            gray = originals.get(page["page"])
            if page.get("image"):
                url = page["image"]
                if not url.startswith("data:image/png;base64,"):
                    raise ValueError("Expected embedded PNG")
                data = base64.b64decode(url.split(",", 1)[1], validate=True)
                with Image.open(io.BytesIO(data), formats=["PNG"]) as img:
                    if (
                        list(img.size) != page["size"]
                        or img.width * img.height > media.MAX_PAGE_PIXELS
                    ):
                        raise ValueError("Invalid embedded page size")
                    embedded = np.asarray(img.convert("L"))
                if gray is not None and not np.array_equal(embedded, gray):
                    raise ValueError("Embedded page differs from supplied source")
                gray = embedded
            if gray is None:
                raise ValueError("Provide the original source for a report without page images")
            if (
                list(gray.shape[::-1]) != page["size"]
                or hashlib.sha256(gray.tobytes()).hexdigest() != page["sha256"]
            ):
                raise ValueError("Raster digest mismatch")
            by_id = {w["id"]: w for w in page["words"]}
            for item in page["findings"]:
                cmp = item["evidence"].get("comparison", {})
                receipt = cmp.get("witness")
                if cmp.get("visible_difference") and self["settings"]["detail"] and receipt is None:
                    raise ValueError("Missing witness for a visible comparison")
                if receipt is None:
                    continue
                stats = replay(receipt, gray)
                word = by_id[item["ids"][0]]
                x, y, r, b = item["box"]
                if "input_box" in item:
                    x_left, t, u, d = word["box"]
                    if (
                        not self["settings"].get("check_edges")
                        or item["input_box"] != word["box"]
                        or not (
                            0 <= x <= x_left < u <= r <= gray.shape[1]
                            and 0 <= y <= t < d <= b <= gray.shape[0]
                        )
                    ):
                        raise ValueError("Invalid boundary inspection coordinates")
                elif word["box"] != item["box"]:
                    raise ValueError("Changed inspection coordinates")
                x0, y0, x1, y1 = receipt["box"]
                if not (x <= x0 < x1 <= r and y <= y0 < y1 <= b) or receipt["box"] != cmp["box"]:
                    raise ValueError("Witness box is not within the claim")
                if receipt["labels"] != cmp["labels"] or receipt["labels"][0] != word["text"]:
                    raise ValueError("Witness labels do not match the claim")
                if (
                    int(np.sign(stats["gap"])) != cmp["preference"]
                    or cmp["flip_pixels"] != stats["flip_pixels"]
                ):
                    raise ValueError("Reported sensitivity disagrees with witness")
                layers = item["evidence"].get("rasters", [])
                if len(layers) != 2 or item["text"] != word["text"]:
                    raise ValueError("Witness and displayed claim do not match")
                a, b_plane = (_reconstruction(layer, r - x, b - y) for layer in layers)
                # Compare the entire displayed planes. Re-cropping the region
                # also catches differences inserted outside the stored patch.
                model = cmp["models"]
                check = compare(
                    gray[y:b, x:r],
                    item["box"],
                    Pair(word["text"], cmp["labels"][1], a, b_plane, model),
                    model["paper"],
                )
                if "envelope" not in cmp and "envelope" not in self["settings"]:
                    check.pop("envelope", None)  # early v1 receipts
                if check != cmp:
                    raise ValueError("Displayed rasters or stability probes disagree with witness")
                witnesses += 1
        _journal(self)
        return {
            "pages": len(self["pages"]),
            "witnesses": witnesses,
            "external_source": source is not None,
        }

    def html(self):
        from .webapp import html

        return html(self)

    def save(self, path):
        target = Path(path)
        if target.suffix == ".html":
            target.write_text(self.html(), encoding="utf-8")
        elif target.suffix == ".json":
            target.write_bytes(canonical(self) + b"\n")
        else:
            raise ValueError("Save reports with a .json or .html extension")
        return target
