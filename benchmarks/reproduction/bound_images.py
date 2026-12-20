"""Restore original PNG encoding *only after* byte-for-byte luminance checks.

The frozen collector regenerates sheets and binds OCR to PNG file hashes.
Pillow's PNG stream can change with zlib builds. This adapter runs the
locked generator in full, checks its key, geometry and every decoded
pixel, then feeds the collector the original, published lossless files.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

from PIL import Image, features

from ..boundary import collect
from ..boundary.generate import digest, generate, write

COORDS = "345526c1fc577b993ba91b6e4cf46392693dbd298ede73dcd4c01c13a67b92d2"
SITES = "f6e1bdcf99032766bdc25cfb7ad10f3e0c5cd4ba246f056fd77bd23ea414e624"


def equal_pixels(generated, archived, pin):
    """Reject any change of size, mode, pixel byte or reference encoding."""
    if digest(archived) != pin:
        raise ValueError(f"Unrecognized archive bytes on {archived.name}")
    with (
        Image.open(generated, formats=["PNG"]) as new,
        Image.open(archived, formats=["PNG"]) as old,
    ):
        if not (
            new.mode == old.mode == "L"
            and new.size == old.size
            and old.n_frames == new.n_frames == 1
        ):
            raise ValueError(f"Changed image dimensions or type on {generated.name}")
        raw = old.tobytes()
        if new.tobytes() != raw:
            raise ValueError(f"Generated pixels changed on {generated.name}")
        return hashlib.sha256(raw).hexdigest()


def bind(catalog, inputs, captures):
    summary = generate(catalog, inputs)
    if digest(inputs / "key.jsonl") != SITES:
        raise ValueError("Generated label key, controls or exclusions changed")
    coords = inputs / "coordinates.jsonl"
    pages = collect.read(coords)
    reads = [collect.read(captures / (tag + ".jsonl")) for tag in collect.READERS]
    originals = {p["id"] for p in collect.read(catalog)}
    differences = []
    pixels = {}
    replacements = []
    for page, pp, tess in zip(pages, *reads, strict=True):
        key = page["id"]
        if not (key == pp["id"] == tess["id"] and pp["sha256"] == tess["sha256"]):
            raise ValueError(f"Unbound reader identities for {key}")
        pinned = pp["sha256"]
        file = inputs / page["image"]
        if digest(file) != page["sha256"]:
            raise ValueError("Regenerated manifest differs from the file")
        if key in originals:
            if page["sha256"] != pinned:
                raise ValueError("Changed original page")
            continue
        stored = captures / "sheets" / file.name
        pixels[key] = equal_pixels(file, stored, pinned)
        if page["sha256"] != pinned:
            differences.append(dict(page=key, generated=page["sha256"], archived=pinned))
            replacements.append((stored, file))
            page["sha256"] = pinned
    # Validate the *entire* original manifest before switching encodings.
    candidate = inputs / "original-encoding.jsonl"
    write(candidate, pages)
    if digest(candidate) != COORDS:
        raise ValueError("Unregistered image, field IDs, positions or order")
    for stored, file in replacements:
        shutil.copyfile(stored, file)
    candidate.replace(coords)
    log = dict(
        changed=differences,
        pixel_sha256=pixels,
        encoder=features.version("zlib"),
        sites=SITES,
        coordinates=COORDS,
    )
    write(inputs / "encoding.json", [log])
    print(
        "Bound",
        len(pixels),
        "regenerated sheets,",
        len(differences),
        "encoding changes",
        flush=True,
    )
    return summary


def rerun(catalog, inputs, captures, output):
    # This CLI executes one study in one process. No registered code, pixel
    # value, OCR record or reference is edited. Only replace the encoder hook.
    original = collect.generate
    try:
        collect.generate = lambda p, q: bind(p, q, captures)
        collect.collect(catalog, inputs, captures, output)
    finally:
        collect.generate = original


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "inputs", "captures", "output"):
        ap.add_argument(name, type=Path)
    rerun(**vars(ap.parse_args()))
