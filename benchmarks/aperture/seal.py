"""Close both reader panels and the separate Jev comparison before scoring.

Call --write only after sealing all outputs. The ordinary invocation checks
the complete package. This module has no path to the reference transcripts.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .captures import RESULTS, bind, manifest, read
from .predict import encode, require, sha
from .provenance import LOCK, validate_job, verify, write_once

ARMS = ("line", "formula")
CURVES = Path(__file__).with_name("curves.json")
SEAL = RESULTS / "PREDICTIONS.json"


def job_checks(folder, panel, settings):
    revision = set()
    for engine, count in (("pp", 2), ("vision", 1), ("tesseract", 1)):
        for part in range(count):
            base = folder / "captures" / f"{panel}-{engine}-{part}"
            meta = base / "runtime.json"
            run = json.loads((base / "provenance.json").read_bytes())
            validate_job(run, json.loads(meta.read_bytes()), settings, sha(meta))
            require(
                (run["panel"], run["engine"], run["part"], run["parts"])
                == (panel, engine, part, count),
                "Wrong job",
            )
            revision.add((run["repo"], run["commit"]))
    require(len(revision) == 1, "Inconsistent capture revisions")
    return revision.pop()


def check_jev(root, line):
    """Rebuild the one-claim request bindings and every score block."""
    from . import judge

    folder = root / "jev/line"
    archive = folder / "input"
    lock = sha(archive / "lock.json")
    jobs, claims = judge.load("line", archive, lock)
    info = json.loads((archive / "lock.json").read_bytes())
    require(
        info["pp_sha256"]
        == [sha(root / f"line/captures/line-pp-{i}/predictions.jsonl") for i in range(2)],
        "Different Jev source scores",
    )
    for row, q in zip(line, claims, strict=True):
        require(
            (row["id"], row["original_sha256"], row["reads"]["original"])
            == (q["id"], q["original_sha256"], q["text"]),
            "Changed Jev claim",
        )
    out = folder / "scores"
    failure = folder / "failure.json"
    if failure.is_file():
        why = json.loads(failure.read_bytes())
        require(
            not out.exists()
            and why["lock"] == lock
            and why["status"] == "failed"
            and len(why["reason"].strip()) >= 20
            and why["runs"]
            and all(type(i) is int and i > 0 for i in why["runs"]),
            "Incomplete Jev failure record",
        )
        return dict(lock=lock, status="failed", failure=sha(failure)), {}
    receipt = json.loads((out / "receipt.json").read_bytes())
    results = out / "results.jsonl"
    require(
        receipt["panel"] == "line"
        and receipt["count"] == len(jobs) == len(line) == 3360
        and receipt["lock"] == lock
        and receipt["results_sha256"] == sha(results),
        "Unexpected Jev receipt",
    )
    notices = sorted((folder / "captures").rglob("notices.txt"))
    require(bool(notices), "Missing Jev score blocks")
    found, blocks = judge.collect(notices, claims, "line", lock)
    require(
        len(found) == len(claims) and blocks == receipt["blocks"],
        "Incomplete or inconsistent Jev blocks",
    )
    result = read(results)
    for i, row in enumerate(result):
        require(row == found[i] and row["id"] == line[i]["id"], "Different Jev score")
        require(
            re.fullmatch("[0-9a-f]{40}", str(row["commit"])) and str(row["run"]).isdigit(),
            "Missing Jev run",
        )
    require(len(result) == len(line), "Incomplete Jev result")
    require(
        receipt["empty"] == sum(r["status"] == "empty" for r in result)
        and receipt["scored"] == len(result) - receipt["empty"]
        and receipt["placeholder"] == sum(r["placeholder"] for r in result),
        "Jev summaries disagree",
    )
    return dict(
        lock=lock,
        status="complete",
        results=sha(results),
        receipt=sha(out / "receipt.json"),
        notices={p.relative_to(folder).as_posix(): sha(p) for p in notices},
    ), {r["id"]: r for r in result}


def preflight(root=RESULTS):
    """Check measurements and code for every arm before returning any rows."""
    config = verify()
    revisions = set()
    rows = {}
    pins = {}
    for panel in ARMS:
        folder = root / panel
        signed = folder / "CAPTURES.sha256"
        require(signed.read_bytes() == manifest(folder), "Altered " + panel + " capture set")
        pins[panel] = sha(signed)
        revisions.add(job_checks(folder, panel, config["settings"]))
    require(len(revisions) == 1, "Changed code between panels")
    repo, commit = revisions.pop()
    for panel in ARMS:
        folder = root / panel
        records = bind(panel, folder / "captures")
        require(
            len(records) == 3360 and len({r["id"] for r in records}) == 3360,
            "Missing or duplicate field",
        )
        require(
            (folder / "priorities.jsonl").read_bytes()
            == "".join(encode(r) + "\n" for r in records).encode(),
            "Different priority scores",
        )
        rows[panel] = records
    receipt, scores = check_jev(root, rows["line"])
    return (
        dict(
            freeze=sha(LOCK), panels=pins, curves=sha(CURVES), repo=repo, commit=commit, jev=receipt
        ),
        rows,
        scores,
    )


def verified(root=RESULTS):
    expected = json.loads((root / "PREDICTIONS.json").read_bytes())
    result, records, jev = preflight(root)
    require(result == expected, "A prediction seal changed")
    return records, jev


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    if p.parse_args().write:
        receipt, _, _ = preflight()
        write_once(SEAL, receipt)
    else:
        verified()
    print(sha(SEAL))
