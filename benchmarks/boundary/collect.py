"""Score the natural transfer and matched location study with registered inputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof import audit, verify
from inkproof.guard import verify_guarded

from ..study.run import _lookup, captured
from ..trials import controlled, read_corpus
from .generate import ARMS, clip, digest, generate, write

READERS = ("ppocr", "tesseract")
BASE = ("visual", "table", "guarded")
NATURAL = ("controlled", *READERS)
PAIRED = (*BASE, "padded", "isolated", "central", *READERS)


def heuristics(crop):
    n, _, stats, _ = cv2.connectedComponentsWithStats((crop < 255).astype(np.uint8), connectivity=8)
    gray = 0
    central = False
    for i in range(1, n):
        x, y, w, h, _ = map(int, stats[i])
        # Any gray component not joined to a digit. Black digits use value zero.
        if np.min(crop[y : y + h, x : x + w]) > 0:
            gray += 1
            central |= 0.25 <= (y + h * 0.5) / len(crop) <= 0.75
    return {"isolated": gray > 0, "central": central}


def measure(gray, claims, name):
    if any(set(w) != {"id", "text", "box"} for w in claims):
        raise ValueError("Unexpected information in claims")
    start, cpu = perf_counter(), process_time()
    if name == "padded":
        claims = [
            {**w, "box": [x - 1, y - 1, r + 1, b + 1]} for w in claims for x, y, r, b in [w["box"]]
        ]
    model = {"visual": verify, "table": audit, "guarded": verify_guarded, "padded": audit}[name]
    result = model(gray, claims, embed=False, detail=False, check_edges=False, coverage=False)
    costs = dict(cpu=process_time() - cpu, elapsed=perf_counter() - start, fields=len(claims))
    rows = {}
    for f in result.findings:
        (q,) = f["ids"]
        e = f["evidence"]
        if q in rows:
            raise RuntimeError("Repeated field")
        test = e.get("challenge", {})
        proposal = test.get("alternative", e.get("proposal"))
        rows[q] = dict(
            status=f["status"],
            kind=f["kind"],
            proposal=proposal,
            score=e.get("review_score", 0),
            suggestion=f["suggestion"],
            guard=test.get("kind"),
            erased=test.get("test", {}).get("minimum_erased"),
        )
    if rows.keys() != {w["id"] for w in claims}:
        raise RuntimeError("Missing observations")
    return rows, costs


def read(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def collect(catalog, inputs, captures, output):
    """Always rebuild the OCR images. Bind any checkpoint to the exact job."""
    summary = generate(catalog, inputs)
    pages = read(inputs / "coordinates.jsonl")
    key = read(inputs / "key.jsonl")
    trials = {p["id"]: {w["id"]: w for w in controlled(p)} for p in read_corpus(catalog)}
    engines = {e: captured(captures / (e + ".jsonl"), e) for e in READERS}
    if any(log.keys() != {p["id"] for p in pages} for log in engines.values()):
        raise ValueError("Wrong collection of captured page IDs")
    pins = dict(
        catalog=digest(catalog),
        plan=digest(Path(__file__).with_name("lock.json")),
        **{e: digest(captures / (e + ".jsonl")) for e in READERS},
        **{n: digest(inputs / (n + ".jsonl")) for n in ("key", "coordinates")},
    )
    output.mkdir(parents=True, exist_ok=True)
    temp = output / ".pages"
    temp.mkdir(exist_ok=True)
    if (output / "fields.jsonl").exists():
        raise FileExistsError("Select a new output folder")
    ledger = []
    runtime = []
    for page in pages:
        pid = page["id"]
        pred = {e: _lookup(log, page) for e, log in engines.items()}
        patchfile = temp / (pid + ".json")
        if patchfile.exists():
            saved = json.loads(patchfile.read_bytes())
            if saved["pins"] != pins:
                raise RuntimeError("Checkpoint inputs changed")
            ledger.extend(saved["records"])
            runtime.extend(saved["timing"])
            continue
        raw = np.asarray(Image.open(inputs / page["image"]).convert("L"))
        natural = pid in trials
        group, arm = (pid, "source") if natural else pid.rsplit("-", 1)
        if not natural and arm not in ARMS:
            raise ValueError("Unknown intervention")
        keys = {w["id"]: w for w in key if w["page"] == group and "excluded" not in w}
        track_names = NATURAL if natural else (arm,)
        timing, register = [], []
        for track in track_names:
            rows = {}
            claims = []
            for field in page["words"]:
                q = field["id"]
                reads = {e: pred[e][q]["text"] for e in READERS}
                confidence = {e: pred[e][q]["confidence"] for e in READERS}
                if natural:
                    m = trials[group][q]
                    claim, truth = (
                        (m["claim"] if track == "controlled" else reads[track]),
                        m["truth"],
                    )
                else:
                    claim = keys[q]["digits"]
                    truth = (keys[q]["symbol"] if arm == "point" else "") + claim
                claims.append(dict(**field, text=claim))
                row = dict(
                    page=group,
                    track=track,
                    **field,
                    truth=truth,
                    claim=claim,
                    reads=reads,
                    confidence=confidence,
                    methods={},
                )
                if not natural:
                    row["controls"] = heuristics(clip(raw, field["box"]))
                    row["controls"].update({e: reads[e] != claim for e in READERS})
                if track == "controlled":
                    row["kind"] = m["kind"]
                rows[q] = row
            for name in BASE if natural else (*BASE, "padded"):
                results, costs = measure(raw, claims, name)
                timing.append(dict(page=group, track=track, method=name, **costs))
                for q, res in results.items():
                    rows[q]["methods"][name] = res
            register.extend(rows.values())
        write(patchfile, [dict(pins=pins, records=register, timing=timing)])
        ledger.extend(register)
        runtime.extend(timing)
        print(pid, len(register), "fields", flush=True)
    write(output / "fields.jsonl", ledger)
    write(output / "times.jsonl", runtime)
    write(output / "inputs.json", [dict(**summary, sha256=pins)])
    write(output / "key.jsonl", key)
    write(output / "coordinates.jsonl", pages)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "inputs", "captures", "output"):
        ap.add_argument(name, type=Path)
    collect(**vars(ap.parse_args()))
