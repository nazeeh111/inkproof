"""Portable digests and per-profile summary for both new source families.

The held-out ledgers are written by the frozen runners. This wrapper neither
changes the job nor retries a failed fit. All files and detailed timings are
kept in the chosen destination.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import PIL

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def fingerprints(folder, name):
    fields = read(folder / "fields.jsonl")
    clean = []
    timing = read(folder / ("times.jsonl" if name == "boundary" else "runtime.jsonl"))
    scores = []
    for v in fields:
        k = (v["page"], v["id"], v.get("track"))
        calls = [v["methods"]] if name == "boundary" else list(v["methods"].values())
        for t in calls:
            for method, z in t.items():
                scores.append([*k, method, z.pop("score")])
        clean.append(v)

    def hash_data(data):
        return sha256(
            json.dumps(
                data, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":")
            ).encode()
        ).hexdigest()

    profiles = {}
    for item in timing:
        entry = profiles.setdefault(item["method"], [0, 0.0, 0.0])
        entry[0] += item["fields"]
        entry[1] += item["elapsed"]
        entry[2] += item["cpu"]
    return dict(
        fields=digest(folder / "fields.jsonl"),
        metrics=digest(folder / "metrics.json"),
        except_review_scores=hash_data(clean),
        scores=hash_data(scores),
        rows=len(clean),
        passes_fields_elapsed_cpu=profiles,
    )


def run(name, out):
    start = perf_counter()

    def command(mod, *args):
        subprocess.run([sys.executable, "-B", "-u", "-m", mod, *map(str, args)], check=True)

    b = ROOT / "benchmarks"
    captures = b / "results/captures" / name
    work = out / name
    if name == "boundary":
        command(
            "benchmarks.reproduction.bound_images",
            b / "pressure/pages.jsonl",
            out / "sheets",
            captures,
            work,
        )
    else:
        command("benchmarks.decimal.run", b / "atmosphere/pages.jsonl", captures, work)
    command(f"benchmarks.{name}.analyze", work)
    counts = fingerprints(work, name)
    elapsed = perf_counter() - start
    record = dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        numpy=np.__version__,
        opencv=cv2.__version__,
        pillow=PIL.__version__,
        elapsed=elapsed,
        child_maxrss=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        lock=digest(b / name / "lock.json"),
        inputs=json.loads((work / "inputs.json").read_bytes()),
        **counts,
    )
    ref = b / "results" / name
    if name == "boundary":
        encoding = json.loads((out / "sheets/encoding.json").read_bytes())
        record["encoder"] = encoding["encoder"]
        record["same_pixels_reencoded"] = len(encoding["changed"])
        record["checked_sheets"] = len(encoding["pixel_sha256"])
    if (ref / "metrics.json").is_file():
        expected = fingerprints(ref, name)
        record["agreement"] = {
            k: counts[k] == expected[k]
            for k in ("fields", "metrics", "scores", "except_review_scores")
        }
    (work / "replay.json").write_text(
        json.dumps(record, allow_nan=False, sort_keys=True, indent=2) + "\n"
    )
    print("INKPROOF_REPLAY", name, json.dumps(record, allow_nan=False, sort_keys=True), flush=True)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(
            "::notice title=InkProof replay::" + json.dumps(record, allow_nan=False, sort_keys=True)
        )
    if record.get("agreement", {}).get("except_review_scores") is False:
        raise SystemExit("Decision or other non-score difference. Compare the two ledgers.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("boundary", "decimal"))
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
