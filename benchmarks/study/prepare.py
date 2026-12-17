"""Separate image-only OCR jobs from claimed readings and scoring labels."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from ..trials import controlled, read_corpus


def prepare(catalog: Path, destination: Path):
    if destination.resolve() == catalog.parent.resolve():
        raise ValueError("Use a fresh directory to separate captures from labels")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "images").mkdir(exist_ok=True)
    counts = dict(pages=0, regions=0, controlled=0, altered=0)
    bare = []
    submitted = []
    for page in read_corpus(catalog):
        source = catalog.parent / page["image"]
        key = page["id"]
        # Use only simple names, even with a third-party catalog.
        if not isinstance(key, str) or any(not (c.isalnum() or c in "-_.") for c in key):
            raise ValueError("Invalid page id")
        filename = "images/" + key + ".png"
        shutil.copyfile(source, destination / filename)
        metadata = {"id": key, "image": filename, "sha256": page["sha256"]}
        fields = [{"id": w["id"], "box": w["box"]} for w in page["words"]]
        trials = controlled(page)
        claims = [dict(id=w["id"], box=w["box"], text=w["claim"]) for w in trials]
        bare.append(dict(metadata, words=fields))
        submitted.append(dict(metadata, words=claims))
        counts["pages"] += 1
        counts["regions"] += len(fields)
        counts["controlled"] += len(claims)
        counts["altered"] += sum(w["claim"] != w["truth"] for w in trials)
    for name, records in [("coordinates", bare), ("claims", submitted)]:
        (destination / (name + ".jsonl")).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf8"
        )
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(prepare(args.catalog, args.destination))
