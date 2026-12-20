"""Project committed public inputs into crops and literal strings only."""

from __future__ import annotations

import argparse
import base64
import json
import re
import runpy
from hashlib import sha256
from pathlib import Path

from assets import checksum, verify
from PIL import Image

PINS = {
    "trials.py": "24da5bbb6fb49ace650b4ef17864206db65f5f1f6270a67280eaf5edba273ca3",
    "corpus/dev.jsonl": "0a7c3c9fc7e44d32ab49105d38e791969cf0025d05f78f3abbe6953bd1bfdbd9",
    "corpus/pages.jsonl": "0fb04909e46d97b859d0e1048af1a73f1e08786160dea27a4bfd6974ceb8d056",
    "results/captures/primary/ppocr.jsonl": "47e3c31ef6e8151933aca6b47e7849fa4202ebb3303c1e9cb54d2fc056c09a40",
    "results/captures/primary/tesseract.jsonl": "854af3c6bd91e71896adab2d79f3efd949bbb6062b7fefddf7b07c00f97fbfab",
}
VIEWS = "dce205c87785f2606136917f3299ddcb26cece4e2fae6c21921c43eb1b0016dc"
READERS = ("ppocr", "tesseract")


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def surface(image):
    # Same white composite as the frozen recognition adapters.
    rgba = image.convert("RGBA")
    rgb = Image.new("RGB", rgba.size, "white")
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    return rgb


def query(image, texts):
    return {
        "size": list(image.size),
        "rgb": base64.b64encode(image.convert("RGB").tobytes()).decode("ascii"),
        "texts": list(dict.fromkeys(texts)),
    }


def source(root, development):
    catalog = "corpus/dev.jsonl" if development else "corpus/pages.jsonl"
    for f in (catalog, "trials.py"):
        verify(root / f, PINS[f])
    trials = runpy.run_path(str(root / "trials.py"))
    for page in trials["read_corpus"](root / catalog):
        with Image.open(root / "corpus" / page["image"]) as im:
            yield page, surface(im), trials["controlled"](page)


def primary(root, development=False):
    reads = {}
    if not development:
        for engine in READERS:
            f = f"results/captures/primary/{engine}.jsonl"
            verify(root / f, PINS[f])
            reads[engine] = rows(root / f)
    for i, (page, image, cases) in enumerate(source(root, development)):
        for engine, captures in reads.items():
            capture = captures[i]
            if (
                capture["engine"] != engine
                or capture["id"] != page["id"]
                or capture["sha256"] != page["sha256"]
                or [w["id"] for w in capture["words"]] != [w["id"] for w in cases]
            ):
                raise ValueError("Capture does not match source")
        for j, case in enumerate(cases):
            if development and j >= 3:
                return
            key = page["id"] + "/" + case["id"]
            pair = [case["truth"], case["foil"]]
            if sha256(key.encode()).digest()[0] % 2:
                pair.reverse()
            extra = [captures[i]["words"][j]["text"] for captures in reads.values()]
            yield key, query(image.crop(case["box"]), pair + extra)


def options(digits):
    if not re.fullmatch("[0-9]{3}", digits):
        raise ValueError("Expected three ASCII digits")
    return ["·" + digits, digits[:2] + "·" + digits[2]]


def pilot(root):
    # The public development material used by benchmarks/matched/predict.py.
    for page, image, cases in source(root, False):
        if page["family"] != "quarter":
            continue
        for case in cases:
            literal = case["truth"]
            if re.fullmatch(r"(?:·[0-9]{3}|[0-9]{2}·[0-9])", literal):
                x, y, r, b = case["box"]
                cx, cy = (x + r) // 2, (y + b) // 2
                im = image.crop((cx - 28, cy - 16, cx + 28, cy + 16)).convert("L")
                yield case["id"], query(im, options(literal.replace("·", "")))


def matched(folder):
    # Use only after the original study has frozen and released the projections.
    manifest = folder / "VIEWS.sha256"
    verify(manifest, VIEWS)
    pins = {}
    for line in manifest.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        pins[name.removeprefix("*").removeprefix("./")] = digest
    for name in ("order.txt", "digits.jsonl"):
        verify(folder / name, pins[name])
    order = (folder / "order.txt").read_text().splitlines()
    if not order or len(set(order)) != len(order):
        raise ValueError("Invalid view order")
    for key, row in zip(order, rows(folder / "digits.jsonl"), strict=True):
        if (
            not re.fullmatch("[a-f0-9]{32}", key)
            or set(row) != {"id", "digits"}
            or row["id"] != key
        ):
            raise ValueError("Expected an opaque ID and three digits")
        name = f"views/{key}.png"
        verify(folder / name, pins[name])
        with Image.open(folder / name) as image:
            box = (12, 6, 68, 38)
            if (
                image.size != (80, 44)
                or image.mode != "RGBA"
                or image.getextrema()[3] != (255, 255)
            ):
                raise ValueError("Expected an opaque RGBA view")
            exterior = image.copy()
            exterior.paste("white", box)
            if exterior.getextrema() != ((255, 255),) * 4:
                raise ValueError("Unexpected surround")
            yield key, query(image.crop(box).convert("L"), options(row["digits"]))


def project(root, panel, matched_dir=None):
    if panel == "smoke":
        fields = list(primary(root, True))
        for key, crop in pilot(root):
            fields.append((key, crop))
            if len(fields) == 5:
                break
    elif panel == "primary":
        fields = list(primary(root))
    elif panel == "pilot":
        fields = list(pilot(root))
    elif panel == "matched" and matched_dir:
        fields = list(matched(matched_dir))
    else:
        raise ValueError("Unknown panel or missing released views")
    if len({k for k, _ in fields}) != len(fields):
        raise ValueError("Repeated field")
    counts = {"smoke": (5, 10), "primary": (1402, 3772), "pilot": (276, 552)}
    if panel in counts and (len(fields), sum(len(q["texts"]) for _, q in fields)) != counts[panel]:
        raise ValueError("Unexpected cohort size")
    return fields


def write(fields, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as stream:
        for _, record in fields:
            stream.write(json.dumps(record, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    print(f"Projected {len(fields)} fields. SHA-256 {checksum(path)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=("smoke", "primary", "pilot", "matched"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--benchmarks", type=Path, default=Path("benchmarks"))
    parser.add_argument("--matched-dir", type=Path)
    args = parser.parse_args()
    write(project(args.benchmarks, args.panel, args.matched_dir), args.path)
