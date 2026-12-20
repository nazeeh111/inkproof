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


def _differences(a, b):
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        for key in a:
            for path, x, y in _differences(a[key], b[key]):
                yield (key, *path), x, y
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for x, y in zip(a, b, strict=True):
            for path, u, v in _differences(x, y):
                yield ("[]", *path), u, v
    elif a != b:
        yield (), a, b


def details(first, second, name):
    """Keep changes to fitted templates distinct from changes to outputs."""
    left, right = [read(p / "fields.jsonl") for p in (first, second)]
    affected = set()
    changes = {}
    samples = []
    for a, b in zip(left, right, strict=True):
        for path, x, y in _differences(a, b):
            if path[:1] == ("methods",) and path[-1:] == ("score",):
                continue
            intermediate = False
            if name == "decimal" and path[:1] in (("rank",), ("unadapted",)):
                intermediate = path[1:2] in (("margin",), ("losses",), ("rivals",), ("minimum",))
            if not intermediate:
                affected.add((a["page"], a["id"]))
            label = ".".join(path[:2] if path[1:2] == ("losses",) else path)
            entry = changes.setdefault(label, [0, 0])
            entry[0] += 1
            if type(x) in (int, float) and type(y) in (int, float):
                entry[1] = max(entry[1], abs(x - y))
            if (
                len(samples) < 3
                and isinstance(x, (int, float, str))
                and isinstance(y, (int, float, str))
            ):
                samples.append([a["page"], a["id"], label, x, y])
    return dict(decision_or_input_changes=len(affected), non_score_deltas=changes, sample=samples)


def drift(first, second, name):
    """Report the scale of score drift separately from decision differences."""

    def load_scores(folder):
        for row in read(folder / "fields.jsonl"):
            methods = row["methods"]
            groups = {row["track"]: methods} if name == "boundary" else methods
            for track, block in sorted(groups.items()):
                for method, v in sorted(block.items()):
                    yield (row["page"], row["id"], track, method), v["score"]

    count = changed = 0
    largest = 0
    for (key, x), (other, y) in zip(load_scores(first), load_scores(second), strict=True):
        if key != other:
            raise ValueError("Unmatched score bindings")
        count += 1
        if x != y:
            changed += 1
            largest = max(largest, abs(x - y))

    def aps(o, keys=()):
        if isinstance(o, dict):
            if "ap" in o:
                yield ".".join(keys), o["ap"]
            for k, v in o.items():
                yield from aps(v, (*keys, k))

    a, b = [dict(aps(json.loads((p / "metrics.json").read_bytes()))) for p in (first, second)]
    if a.keys() != b.keys():
        raise ValueError("Unmatched AP metrics")
    gaps = {k: b[k] - a[k] for k in a if a[k] != b[k]}
    return dict(
        scores=count,
        changed=changed,
        max_abs=largest,
        ap_compared=len(a),
        ap_changed=len(gaps),
        max_abs_ap=max(map(abs, gaps.values()), default=0),
        ap_deltas=gaps,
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
        record["drift"] = drift(ref, work, name)
        record["differences"] = details(ref, work, name)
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
    if record.get("differences", {}).get("decision_or_input_changes"):
        raise SystemExit("Input or decision difference. Compare the two ledgers.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("boundary", "decimal"))
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
