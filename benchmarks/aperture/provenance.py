"""Freeze analysis choices before a paired acquisition and bind each shard.

This module only reads code, opaque inventories and reader settings. The
run receipt identifies a checkout, not an independently signed attestation.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from .predict import ENGINES, ROOT, require, sha

HERE = Path(__file__).parent
LOCK = HERE / "freeze.json"
SOURCES = (
    ".github/workflows/aperture.yml",
    ".github/workflows/aperture-jev.yml",
    *(
        "benchmarks/aperture/" + k
        for k in (
            "PLAN.md",
            "CENSUS.md",
            "predict.py",
            "judge.py",
            "metrics.py",
            "evaluate.py",
            "decisions.py",
            "pairs.py",
            "captures.py",
            "seal.py",
            "provenance.py",
            "curves.json",
        )
    ),
    *(
        "src/inkproof/" + k + ".py"
        for k in (
            "aperture",
            "aperture_reader",
            "conditional",
            "context",
            "ctc_window",
            "portable",
            "reader",
        )
    ),
    *(
        "benchmarks/extractors/" + k
        for k in (
            "recognize.py",
            "fetch_models.py",
            "tesseract.cjs",
            "vision/reader.py",
            "vision/vision.m",
            "vision/build.sh",
        )
    ),
    "src/inkproof/assets/Tinos.ttf",
    *(
        "benchmarks/jev/" + k
        for k in (
            "assets.py",
            "engine.py",
            "ledger.py",
            "project.py",
            "recover.py",
            "requirements-linux.txt",
        )
    ),
    "benchmarks/gazette-lines/BLIND.sha256",
    "benchmarks/gazette-census/BLIND.sha256",
)


def configuration(engine, record):
    """Pin concrete reader options. Preserve host patch versions in runtime.json."""
    require(record["engine"] == engine and engine in ENGINES, "Unknown reader")
    x = record["settings"].copy()
    if engine == "vision":
        x.pop("load_seconds")
        x.pop("version")  # framework and model revision are explicit options
        options = x["options"].copy()
        options.pop("system")
        x["options"] = options
    elif engine == "tesseract":
        x.pop("node")
    else:
        x.pop("python")
    return dict(system=record["system"], arch=record["arch"], settings=x)


def content():
    base = ROOT / "benchmarks/results/aperture/development/captures"
    settings = {}
    for k in ENGINES:
        ref = base / f"development-{k}-0/runtime.json"
        settings[k] = configuration(k, json.loads(ref.read_bytes()))
    return dict(settings=settings, files={k: sha(ROOT / k) for k in SOURCES})


def verify():
    record = json.loads(LOCK.read_bytes())
    require(record == content(), "Different method or reference configuration")
    return record


def write_once(path, record):
    with path.open("x", encoding="utf-8") as f:
        print(json.dumps(record, sort_keys=True, indent=2), file=f)


def validate_job(run, meta, settings, meta_sha):
    for key in ("panel", "engine", "part", "parts"):
        require(run[key] == meta[key], "Different job assignment")
    require(
        configuration(meta["engine"], meta) == settings[meta["engine"]], "Reader settings differ"
    )
    require(
        run["runtime_sha256"] == meta_sha and run["lock"] == sha(LOCK), "Wrong run configuration"
    )
    require(
        re.fullmatch("[0-9a-f]{40}", run["commit"])
        and re.fullmatch("[1-9][0-9]*", run["run"])
        and re.fullmatch("[1-9][0-9]*", run["attempt"]),
        "Unbound run",
    )


def stamp(folder):
    meta_sha = sha(folder / "runtime.json")
    meta = json.loads((folder / "runtime.json").read_bytes())
    if meta["panel"] == "development":
        return
    config = verify()["settings"]
    rec = dict(
        repo=os.environ["GITHUB_REPOSITORY"],
        commit=os.environ["GITHUB_SHA"],
        run=os.environ["GITHUB_RUN_ID"],
        attempt=os.environ["GITHUB_RUN_ATTEMPT"],
        runtime_sha256=meta_sha,
        lock=sha(LOCK),
        panel=os.environ["PANEL"],
        engine=os.environ["ENGINE"],
        part=int(os.environ["PART"]),
        parts=int(os.environ["PARTS"]),
    )
    validate_job(rec, meta, config, meta_sha)
    write_once(folder / "provenance.json", rec)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--job", type=Path)
    a = p.parse_args()
    if a.freeze:
        write_once(LOCK, content())
    elif a.job:
        stamp(a.job)
    else:
        verify()
        print(sha(LOCK))
