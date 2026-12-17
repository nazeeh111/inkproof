"""Create a separate image and pair projection of the frozen trials."""

from __future__ import annotations

import argparse
import json
import shutil
from hashlib import sha256
from pathlib import Path

from benchmarks import trials

from .shared import ROOT, canonical, digest, freeze, verify_files


def pair(page_id, trial):
    reverse = sha256((page_id + "/" + trial["id"]).encode()).digest()[0] % 2
    return [trial["truth"], trial["foil"]][:: 1 - 2 * reverse]


def projection(page, cases):
    return {
        "id": page["id"],
        "image": f"images/{page['sha256']}.png",
        "sha256": page["sha256"],
        "words": [{"id": t["id"], "box": t["box"], "pair": pair(page["id"], t)} for t in cases],
    }


def cohort(catalog: Path, smoke: bool):
    verify_files(Path(trials.__file__).resolve(), ROOT / "benchmarks/study/run.py")
    name = "dev" if smoke else "pages"
    if digest(catalog) != freeze()[f"benchmarks/corpus/{name}.jsonl"]:
        raise ValueError(f"Expected frozen {name}.jsonl")
    total = 0
    families = set()
    for page in trials.read_corpus(catalog):
        cases = trials.controlled(page)
        if smoke:
            cases = cases[: 6 - total]
        if not cases:
            raise ValueError("Empty page")
        families.add(page["family"])
        total += len(cases)
        yield page, cases
        if smoke and total == 6:
            return
    if smoke or total != 1402 or len(families) != 6:
        raise ValueError("Unexpected cohort size")


def project(catalog: Path, directory: Path, *, smoke=False):
    jobs = []
    for page, cases in cohort(catalog, smoke):
        jobs.append((catalog.parent / page["image"], projection(page, cases)))
    directory.mkdir(parents=True)
    (directory / "images").mkdir()
    for source, query in jobs:
        target = directory / query["image"]
        shutil.copyfile(source, target)
        if digest(target) != query["sha256"] or target.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Image changed or not PNG")
    path = directory / "queries.jsonl"
    path.write_text("".join(canonical(q) for _, q in jobs), encoding="utf-8")
    return {
        "pages": len(jobs),
        "fields": sum(len(q["words"]) for _, q in jobs),
        "queries_sha256": digest(path),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--smoke", action="store_true", help="Six development fields only")
    print(json.dumps(project(**vars(parser.parse_args()))))
