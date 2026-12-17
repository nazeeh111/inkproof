"""Bind one page of OCR readings to InkProof word boxes without using labels."""

import argparse
import json
from pathlib import Path

from recognize import read_record


def bind(manifest: Path, predictions: Path):
    record = json.loads(manifest.read_text(encoding="utf-8"))
    page_id, sha, image, boxes = read_record(record, manifest.parent)
    outputs = json.loads(predictions.read_text(encoding="utf-8"))
    if outputs["id"] != page_id or outputs["sha256"] != sha:
        raise ValueError("Prediction page or image checksum mismatch")
    words = []
    for (key, box), word in zip(boxes, outputs["words"], strict=True):
        if word["id"] != key or not isinstance(word["text"], str):
            raise ValueError("Prediction field ID or literal mismatch")
        words.append({"id": key, "box": box, "text": word["text"]})
    return {"size": list(image.size), "words": words}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("predictions", type=Path)
    args = parser.parse_args()
    print(json.dumps(bind(args.manifest, args.predictions), ensure_ascii=False, indent=2))
