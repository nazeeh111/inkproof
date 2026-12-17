"""Count exact agreement and agreement errors in a labeled OCR development sweep."""

import argparse
import json
from collections import Counter
from pathlib import Path

from fetch_models import digest


def load(directory: Path, key: str) -> list[dict]:
    return [
        json.loads(row)
        for row in (directory / f"{key}.jsonl").read_text(encoding="utf-8").splitlines()
        if row.strip()
    ]


def count(directory: Path):
    totals = Counter()
    errors = Counter()
    pages = set()
    sources = (load(directory, k) for k in ("pages", "truth", "ppocr", "tesseract"))
    for coords, truth, pp, tess in zip(*sources, strict=True):
        if not (coords["id"] == truth["id"] == pp["id"] == tess["id"]):
            raise ValueError("Page order differs across files")
        if coords["id"] in pages:
            raise ValueError("Duplicate page ID")
        pages.add(coords["id"])
        source = (directory / coords["image"]).resolve()
        if not source.is_relative_to(directory.resolve()):
            raise ValueError("Image outside the manifest directory")
        sha = digest(source)
        if not sha == coords["sha256"] == pp["sha256"] == tess["sha256"]:
            raise ValueError("Source image mismatch")
        if pp["engine"] != "ppocr" or tess["engine"] != "tesseract":
            raise ValueError("Unexpected engine name")
        records = (rec["words"] for rec in (coords, truth, pp, tess))
        seen = set()
        for field, reference, a, b in zip(*records, strict=True):
            if not field["id"] == reference["id"] == a["id"] == b["id"]:
                raise ValueError("Field order differs across files")
            if field["id"] in seen:
                raise ValueError("Duplicate field ID")
            seen.add(field["id"])
            totals["fields"] += 1
            totals["ppocr_errors"] += int(reference["text"] != a["text"])
            totals["tesseract_errors"] += int(reference["text"] != b["text"])
            if a["text"] != b["text"] or a["text"] == "":
                continue
            high = min(a["confidence"], b["confidence"]) >= 0.90
            totals["agreement"] += 1
            totals["high_agreement"] += int(high)
            if a["text"] != reference["text"]:
                totals["agreement_errors"] += 1
                totals["high_agreement_errors"] += int(high)
                if high:
                    errors[(reference["text"], a["text"])] += 1
    return {
        "pages": len(pages),
        "counts": dict(totals),
        "high_agreement_errors": [
            {"source": a, "reading": b, "fields": n} for (a, b), n in sorted(errors.items())
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(count(args.directory), indent=2, ensure_ascii=False))
