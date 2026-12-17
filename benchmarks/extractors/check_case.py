"""Audit captured or regenerated relay OCR against the original two crops."""

import argparse
import json
from pathlib import Path

from fetch_models import digest
from PIL import Image, ImageChops


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_case(directory: Path):
    def load(name):
        return json.loads((directory / (name + ".jsonl")).read_text(encoding="utf-8"))

    pages = load("pages")
    truth = load("truth")
    image_path = (directory / pages["image"]).resolve()
    require(image_path.is_relative_to(directory.resolve()), "Unexpected image path")
    sha = digest(image_path)
    require(pages["sha256"] == sha, "Image checksum changed")
    ids = [item["id"] for item in pages["words"]]
    require(len(set(ids)) == len(ids) == 24, "Expected 24 unambiguous fields")
    require(
        [item["id"] for item in truth["words"]] == ids and truth["id"] == pages["id"],
        "Reference labels do not match the coordinate file",
    )
    target, control = truth["target"], truth["control"]
    labels = {w["id"]: w["text"] for w in truth["words"]}
    require(labels[target] == ".147" and labels[control] == "147", "Unexpected source pair")
    boxes = {w["id"]: w["box"] for w in pages["words"]}
    with Image.open(image_path) as source:
        field, other = source.crop(boxes[target]), source.crop(boxes[control])
    require(field.size == other.size, "Control has a different size")
    delta = ImageChops.difference(field, other)
    bounds = delta.getbbox()
    require(
        bounds and list(bounds) == truth["difference_box"] and bounds[2] <= 17,
        "The only change allowed is within the leading mark",
    )
    left, top, right, bottom = bounds
    x, y = boxes[target][:2]
    changed = sum(delta.histogram()[1:])
    engines = {}
    for engine in ("ppocr", "tesseract"):
        rec = load(engine)
        require(
            rec["engine"] == engine and rec["id"] == pages["id"] and rec["sha256"] == sha,
            f"Unbound {engine} record",
        )
        require([w["id"] for w in rec["words"]] == ids, f"Unexpected {engine} field order")
        errors = [w["id"] for w in rec["words"] if w["text"] != labels[w["id"]]]
        require(errors == [target], f"{engine} error pattern changed to {errors}")
        pair = {
            w["id"]: [w["text"], w["confidence"]]
            for w in rec["words"]
            if w["id"] in (target, control)
        }
        for key in (target, control):
            require(
                pair[key][0] == "147" and 0.9 <= pair[key][1] <= 1,
                f"{engine} failed replication at {key}",
            )
        engines[engine] = pair
    return {
        "image_sha256": sha,
        "changed_pixels": changed,
        "max_absolute_difference": delta.getextrema()[1],
        "difference_box_page": [x + left, y + top, x + right, y + bottom],
        "target": target,
        "control": control,
        "ocr": engines,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(check_case(args.directory), indent=2))
