"""Package the two 487 scores, their own source windows and an adverse control."""

from __future__ import annotations

import argparse
import base64
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof.contamination import border_envelope
from inkproof.leading import first_run
from inkproof.positions import _contrast, _zones

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "benchmarks"
OUT = ROOT / "examples/487"
FILE = ROOT / "src/inkproof/web/twin_cases.js"
LEFT = "acba076384f6251af912319fa0df04a6"
RIGHT = "db2757a78d88315ca755bcefc89c6f84"
ADVERSE = "e1d9d1177db55f2e337e36f6f6863fb4"


def select(name, key, field="id"):
    (row,) = [r for r in map(json.loads, (B / name).read_bytes().splitlines()) if r[field] == key]
    return row


def write(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Different existing bytes in " + path.name)
    else:
        path.write_bytes(data)


def build(cache=None):
    OUT.mkdir(parents=True, exist_ok=True)
    cases = []
    for key, letter in [(LEFT, "A"), (RIGHT, "B"), (ADVERSE, "rule")]:
        if key == RIGHT:
            ref = select("birr-pairs/sealed/key.jsonl", key)
            path = B / "birr-pairs/views" / (key + ".png")
            with Image.open(path) as im:
                field = im.convert("L").crop((12, 6, 68, 38))
            sheet = B / "birr-pairs/sources/1873-002.png"
            page_sha = sha256(sheet.read_bytes()).hexdigest()
            source = "Birr Castle · May 1873 · p. 20"
            scale = (168, 72)
            style = "raised"
        else:
            ref = select("gazette/sealed/labels.jsonl", key)
            path = B / "gazette/blind/images" / (key + ".png")
            with Image.open(path) as im:
                field = im.convert("L")
            page_sha = ref["scan_sha256"]
            source = "German Imperial Gazette · " + ref["scan"][:4]
            sheet = (cache / (ref["scan"] + ".jpg")) if cache else None
            scale = (378, 162) if key == LEFT else None
            style = "baseline"
        if key == RIGHT:
            with Image.open(sheet) as im:
                page_pixels = sha256(im.convert("L").tobytes()).hexdigest()
        else:
            page_pixels = select("gazette/source_audit/images.jsonl", ref["scan"], "scan")[
                "grayscale_sha256"
            ]
        box = ref["box"]
        x, y, r, b = box
        w, h = field.size
        if (r - x, b - y) != field.size:
            raise ValueError("Incorrect field dimensions")
        origin = dict(
            box=box,
            source_sha256=page_sha,
            page_sha256=page_pixels,
            pixel_sha256=sha256(field.tobytes()).hexdigest(),
            image_sha256=sha256(path.read_bytes()).hexdigest(),
        )
        item = dict(
            id=key,
            letter=letter,
            credit=source,
            style=style,
            origin=origin,
            label=ref.get("label", ref.get("text")),
            size=[w, h],
            gray=base64.b64encode(field.tobytes()).decode(),
        )
        if key == ADVERSE:
            a = np.asarray(field)
            test = border_envelope(a, 4)
            if test != json.loads((ROOT / "examples/434/rule.json").read_bytes()):
                raise ValueError("Unexpected attribution control")
            item["digits"] = ref["digits"]
            item["envelope"] = [row["distance"] for row in test["envelope"]["trials"]]
            cases.append(item)
            continue
        rec = select("results/separator/agreements.jsonl", key)
        if rec["text"] != "487" or not rec["high"] or rec["label"] != item["label"]:
            raise ValueError("Missing high-score agreement")
        item.update(
            pp=rec["pp"],
            vision=rec["vision"],
            tesseract=rec["tesseract"],
            third_score=rec["third_score"],
            digits=rec["text"],
        )
        sw, sh = scale
        i, j = (x + r - sw) // 2, (y + b - sh) // 2
        context = OUT / f"context-{letter}.gray"
        if sheet:
            if sha256(sheet.read_bytes()).hexdigest() != page_sha:
                raise ValueError("Original page digest")
            with Image.open(sheet) as page:
                whole = page.crop((i, j, i + sw, j + sh)).convert("L")
            write(context, whole.tobytes())
        samples = context.read_bytes()
        raw = Image.frombytes("L", scale, samples).crop((x - i, y - j, r - i, b - j)).tobytes()
        if raw != field.tobytes():
            raise ValueError("Context disagrees with the registered source")
        item.update(context=base64.b64encode(samples).decode(), frame=[i, j, i + sw, j + sh])
        a = np.asarray(field)
        levels = _contrast(a)
        frame = _zones(a <= levels[0], "baseline")
        evidence = first_run(a, body=frame["body"], levels=levels, budget=2)
        if evidence["distance"] != (4 if key == RIGHT else 0):
            raise ValueError("Unreproduced first stroke")
        write(
            OUT / f"first-{letter}.json",
            (json.dumps(evidence, sort_keys=True, indent=2) + "\n").encode(),
        )
        write(OUT / f"crop-{letter}.gray", raw)
        item["body"] = frame["body"]
        item["levels"] = list(levels)
        for k in range(5):
            e = first_run(a, body=frame["body"], levels=levels, budget=k)
            if e["status"] == "forced" and not e["minimum_proved"]:
                raise ValueError("Size bound open for the demonstration")
        cases.append(item)
    body = json.dumps(cases, ensure_ascii=False, separators=(",", ":"), sort_keys=True).replace(
        "<", "\\u003c"
    )
    return (
        "// Generated by tools/paired_demo.py. Source credits in demo/NOTICE.md.\nconst TwinCases = "
        + body
        + ";\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gazette-pages", type=Path, help="Directory with original Mannheim JPEGs")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    text = build(args.gazette_pages)
    if args.check:
        if FILE.read_text() != text:
            raise ValueError("Changed example bundle")
    else:
        FILE.write_text(text)
    print("Verified both 487 readings and the border control")
