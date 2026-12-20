# SPDX-License-Identifier: Apache-2.0
"""Project secondary literal disagreements, well measurements and relay controls."""

from __future__ import annotations

import argparse
import json
import shutil
from collections import defaultdict
from pathlib import Path

from benchmarks.ctc.project import cohort, projection
from benchmarks.ctc.shared import ROOT, canonical, digest

B = ROOT / "benchmarks"
CATALOG = B / "corpus/pages.jsonl"
STUDY = B / "results/primary"
CASES = B / "results/engineering/fields.jsonl"
RELAY = B / "extractors/relay"
PRIMARY_SHA = "acb2fee0359c2717b3e500218b48ecd102515c6ef41e488ef8c4fd676a48ecbd"


def check(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Changed source {path.name}")


def real_cases():
    """Include every literal wrong agreement between the original two recognizers."""
    fields = STUDY / "fields.jsonl"
    check(fields, PRIMARY_SHA)
    pairs = defaultdict(list)
    for row in map(json.loads, fields.read_bytes().splitlines()):
        if row["track"] != "ppocr" or not row["agreed"] or row["claim"] == row["truth"]:
            continue
        pairs[row["page"]].append(
            dict(
                id=row["id"],
                box=row["box"],
                truth=row["truth"],
                foil=row["claim"],
                high=row["high"],
            )
        )
    if sum(map(len, pairs.values())) != 32:
        raise ValueError("Changed shared disagreement cohort")
    for page, controls in cohort(CATALOG, False):
        cases = pairs.pop(page["id"], [])
        if not cases:
            continue
        original = {c["id"]: c for c in controls}
        for case in cases:
            if any(case[k] != original[case["id"]][k] for k in ("box", "truth")):
                raise ValueError("Incorrect held-out field")
        yield CATALOG.parent / page["image"], projection(page, cases), cases
    if pairs:
        raise ValueError("Unmatched source")
    check(CASES, "c90147574771452f913ed97c67b7348a9c53a9627639eb50bec17db9f70721b9")
    examples = {
        "wsp887-120-r11c03": (
            "ppocr",
            "bd96a784a0782f407702a02c2c61ddd316282c0df6bc483843a51a3d74ef8dc7",
        ),
        "wsp887-144-r14c04": (
            "controlled",
            "0b1a8d2bcbdeaefe4c22b940e66deb303f79db961ef5479b88e8b7096b8c5165",
        ),
    }
    for row in map(json.loads, CASES.read_bytes().splitlines()):
        if row["id"] not in examples:
            continue
        foil, expected = examples.pop(row["id"])
        cases = [
            dict(
                id=row["id"], box=row["box"], truth=row["claims"]["clean"], foil=row["claims"][foil]
            )
        ]
        page = dict(id=row["page"], sha256=expected)
        image = B / "engineering/images" / (page["id"] + ".png")
        check(image, expected)
        yield image, projection(page, cases), cases
    if examples:
        raise ValueError("Missing well example")


def relay_cases():
    image = RELAY / "relay.png"
    claims = RELAY / "claims.json"
    check(image, "6bc77da472d46d0d7c3eba250fcb27cdf2b9627046be1d8d1d28a7fe0736d1f5")
    check(claims, "dbe614ba017a84139c4c41af0ab9c352107ecf6c4a86a728d309456ae3a34e36")
    targets = {"r3c2": ".147", "r5c2": "147"}
    cases = [
        dict(id=w["id"], box=w["box"], truth=targets[w["id"]])
        for w in json.loads(claims.read_bytes())["words"]
        if w["id"] in targets
    ]
    words = [dict(id=c["id"], box=c["box"], pair=["147", ".147"]) for c in cases]
    key = digest(image)
    if [w["id"] for w in words] != list(targets):
        raise ValueError("Missing relay fields")
    yield image, dict(id="relay", image=f"images/{key}.png", sha256=key, words=words), cases


def project_cases(directory: Path, relay: bool):
    jobs = list(relay_cases() if relay else real_cases())
    (directory / "images").mkdir(parents=True)
    for path, page, _ in jobs:
        dest = directory / page["image"]
        shutil.copyfile(path, dest)
        check(dest, page["sha256"])
    queries = directory / "queries.jsonl"
    queries.write_bytes("".join(canonical(q) for _, q, _ in jobs).encode())
    print(digest(queries))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--relay", action="store_true")
    project_cases(**vars(parser.parse_args()))
