"""Lock, score and verify a blind matched cohort without reading a reference file."""

from __future__ import annotations

import argparse
import json
import math
import platform
import re
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import PIL

from benchmarks.ctc.likelihood import encode
from benchmarks.ctc.score import Scorer, extractor
from benchmarks.ctc.shared import FONT, ROOT, canonical, digest

HERE = Path(__file__).resolve().parent
BOX = (12, 6, 68, 38)
MARKS = {"raised": "·", "period": "."}
METHODS = (*MARKS, "pooled")


def queries(order, skeletons):
    ids = order.decode("ascii").splitlines()
    if len(set(ids)) != len(ids) or any(not re.fullmatch("[0-9a-f]{32}", i) for i in ids):
        raise ValueError("Expected distinct opaque IDs")
    for field, line in zip(ids, skeletons.splitlines(), strict=True):
        row = json.loads(line)
        if (
            not isinstance(row, dict)
            or set(row) != {"id", "digits"}
            or row["id"] != field
            or not isinstance(row["digits"], str)
            or not re.fullmatch("[0-9]{3}", row["digits"])
        ):
            raise ValueError("Expected only the ordered ID and three ASCII digits")
        yield row


def commitment(study, models, fetch):
    fetch.verify(models, "ppocr")
    if any((study / name).is_symlink() for name in ("order.txt", "digits.jsonl", "views")):
        raise ValueError("Use local files and a local views directory")
    order = (study / "order.txt").read_bytes()
    skeletons = (study / "digits.jsonl").read_bytes()
    jobs = list(queries(order, skeletons))
    if len(jobs) != 406:
        raise ValueError("Expected the complete matched study")
    for job in jobs:
        path = study / "views" / (job["id"] + ".png")
        if path.is_symlink():
            raise ValueError("Use local PNG files")
        job["sha256"] = digest(path)
    dependencies = [
        ROOT / "benchmarks" / name
        for name in (
            "__init__.py",
            "ctc/__init__.py",
            "ctc/likelihood.py",
            "ctc/score.py",
            "ctc/shared.py",
            "extractors/fetch_models.py",
            "extractors/recognize.py",
            "freeze.json",
            "matched/PLAN.md",
        )
    ]
    source = {p.relative_to(ROOT).as_posix(): digest(p) for p in [*dependencies, FONT]}
    for name in ("__init__.py", "PLAN.md", "score.py"):
        source["benchmarks/paired_ctc/" + name] = digest(HERE / name)
    lock = {
        "fields": len(jobs),
        "box": BOX,
        "source_sha256": source,
        "model_sha256": fetch.FILES["ppocr"][0][2],
        "order_sha256": sha256(order).hexdigest(),
        "digits_sha256": sha256(skeletons).hexdigest(),
        "ordered_queries_sha256": sha256("".join(map(canonical, jobs)).encode()).hexdigest(),
    }
    return canonical(lock).encode(), jobs


def aperture(image):
    if image.mode != "RGB" or image.size != (80, 44):
        raise ValueError("Expected an 80 × 44 RGB view")
    crop = image.crop(BOX)
    surround = image.copy()
    surround.paste("white", BOX)
    if surround.getextrema() != ((255, 255),) * 3:
        raise ValueError("Nonwhite synthetic surround")
    return crop


def decisions(raw):
    if set(raw) != set(MARKS):
        raise ValueError("Expected both point styles")
    scores = {}
    for style, pair in raw.items():
        if pair is None:
            continue
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected two log probabilities per style")
        values = []
        for value in pair:
            if value == "-inf":
                values.append(-math.inf)
            elif type(value) in (float, int):
                values.append(encode(float(value)))
            else:
                raise ValueError("Invalid score")
        scores[style] = values
    if len(scores) == 2:
        scores["pooled"] = np.logaddexp(scores["raised"], scores["period"])
    result = dict.fromkeys(METHODS)
    for method, (a, b) in scores.items():
        result[method] = None if a == b else 0 if a > b else 2
    return result


def compare(scorer, crop, digits):
    """The model receives one native crop and its three digits only."""
    styles = [name for name, c in MARKS.items() if all(x in scorer.tokens for x in c + digits)]
    texts = [digits[:k] + MARKS[name] + digits[k:] for name in styles for k in (0, 2)]
    values = scorer.likelihoods(crop, texts)
    if values is None or len(values) != len(texts):
        raise ValueError("Incomplete CTC scores")
    raw = dict.fromkeys(MARKS)
    for i, name in enumerate(styles):
        raw[name] = values[2 * i : 2 * i + 2]
    return {"log_ctc": raw, "choice": decisions(raw)}


def write_once(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def score(recognize, models, study, jobs, directory, lock_hash):
    directory.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    reader = recognize.PPRecognizer(models)
    try:
        reader.cv2.setNumThreads(1)
        scorer = Scorer(reader)
        loaded = perf_counter()
        rows = []
        inference = 0.0
        for job in jobs:
            query = {
                "id": job["id"],
                "image": "views/" + job["id"] + ".png",
                "sha256": job["sha256"],
                "words": [],
            }
            _, _, image, _ = recognize.read_record(query, study)
            crop = aperture(image)
            before = perf_counter()
            result = compare(scorer, crop, job["digits"])
            inference += perf_counter() - before
            rows.append(canonical({**job, **result}))
        elapsed = perf_counter() - loaded
        runtime = {
            "lock_sha256": lock_hash,
            "fields": len(rows),
            "version": reader.version,
            "options": dict(reader.options, decoder="raw CTC forward, all frames, blank 0"),
            "pillow": PIL.__version__,
            "python": platform.python_version(),
            "platform": [platform.system(), platform.machine()],
            "load_seconds": round(loaded - start, 6),
            "compare_seconds": round(inference, 6),
            "total_after_load_seconds": round(elapsed, 6),
        }
    finally:
        reader.close()
    data = "".join(rows).encode()
    runtime["predictions_sha256"] = sha256(data).hexdigest()
    write_once(directory / "predictions.jsonl", data)
    write_once(directory / "runtime.json", canonical(runtime).encode())


def verify(directory, jobs, lock_hash):
    runtime = json.loads((directory / "runtime.json").read_bytes())
    data = (directory / "predictions.jsonl").read_bytes()
    checksum = sha256(data).hexdigest()
    if (
        runtime["lock_sha256"] != lock_hash
        or runtime["predictions_sha256"] != checksum
        or runtime["fields"] != len(jobs)
    ):
        raise ValueError("Run manifest mismatch")
    unresolved = dict.fromkeys(METHODS, 0)
    for job, line in zip(jobs, data.splitlines(keepends=True), strict=True):
        raw = json.loads(line)["log_ctc"]
        choice = decisions(raw)
        if canonical(dict(job, log_ctc=raw, choice=choice)).encode() != line:
            raise ValueError("Changed input, order or decision")
        for key, value in choice.items():
            unresolved[key] += int(value is None)
    return dict(predictions_sha256=checksum, fields=len(jobs), unresolved=unresolved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("lock", type=Path)
    parser.add_argument("--models", required=True, type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--run", type=Path)
    action.add_argument("--verify", type=Path)
    parser.add_argument("--expect", help="Required SHA-256 of the pre-scoring lock for run/verify")
    args = parser.parse_args()
    recognize, fetch = extractor()
    data, jobs = commitment(args.study, args.models, fetch)
    lock_hash = sha256(data).hexdigest()
    if not (args.run or args.verify):
        if args.expect:
            parser.error("--expect requires --run or --verify")
        write_once(args.lock, data)
        if digest(args.lock) != lock_hash:
            raise ValueError("Lock write failed")
        print(lock_hash)
        return
    if args.expect != lock_hash or data != args.lock.read_bytes():
        raise ValueError("Changed or missing pre-scoring commitment")
    if args.run:
        score(recognize, args.models, args.study, jobs, args.run, lock_hash)
    print(canonical(verify(args.run or args.verify, jobs, lock_hash)), end="")


if __name__ == "__main__":
    main()
