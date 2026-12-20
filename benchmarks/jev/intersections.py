"""After scoring, cross-check the numeric agreements, resource claims and example scores."""

from __future__ import annotations

import json
import sys
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import ledger
import project

B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B.parent))

from benchmarks.extractors.vision.agreements import ENGINES, join  # noqa: E402
from benchmarks.trials import NUMERIC  # noqa: E402


def require(test):
    if not test:
        raise ValueError("Different projection, coverage or scores")


def times(directory, queries, name):
    runs = []
    visited = set()
    total = 0
    seconds = 0
    for notice in sorted(directory.glob("*.txt")):
        for handle in ledger.PATTERN.finditer(notice.read_text()):
            row = ledger.decode(handle[0])
            ledger.check(row, queries, name)
            start = row["start"]
            stop = start + len(row["scores"])
            keys = set(range(start, stop))
            require(keys.isdisjoint(visited))
            visited.update(keys)
            calls = sum(map(len, row["scores"]))
            total += calls
            seconds += row["seconds"]
            runs.append(
                dict(
                    job=notice.stem,
                    run=row["runtime"]["run"],
                    first=start,
                    stop=stop,
                    probes=row["probes"],
                    seconds=row["seconds"],
                    calls=calls,
                )
            )
    require(visited == set(range(len(queries))))
    return dict(calls=total, seconds=seconds, blocks=runs)


def changes(truth, claim):
    if claim == truth:
        return "exact"
    correct, value = [s.replace(" ", "") for s in (truth, claim)]
    if correct == value:
        return "space"
    if correct.replace("·", ".") == value.replace("·", "."):
        return "height"

    def digits(s):
        return "".join(v for v in s if v in "0123456789")

    return "mark" if digits(correct) == digits(value) else "digit"


def group(named, filtered, rows):
    selected = []
    for f in rows:
        readers = f["claims"]
        claim = readers[named[0]]
        if not claim.strip() or any(readers[e] != claim for e in named):
            continue
        if filtered and any((f["confidence"][e] or 0) < 0.90 for e in named):
            continue
        z = f["results"][named[0]]["table"]
        selected.append(
            dict(
                page=f["page"],
                id=f["id"],
                box=f["box"],
                claim=claim,
                truth=f["truth"],
                type=changes(f["truth"], claim),
                table=z["status"],
                table_pick=z["proposal"],
                grammar=bool(NUMERIC.fullmatch(claim)),
                jev=f["consistency"][claim],
                score_reference=f["consistency"][f["truth"]],
            )
        )
    modes = Counter(r["type"] for r in selected)

    def flags(test):
        return dict(Counter(r["type"] for r in selected if test(r)))

    errors = [r for r in selected if r["truth"] != r["claim"]]
    return dict(
        n=len(selected),
        counts=dict(modes),
        grammar_flags=flags(lambda r: not r["grammar"]),
        table_flags=flags(lambda r: r["table"] == "flag"),
        jev_below_half=flags(lambda r: r["jev"] < 0.5),
        jev_below_half_or_table=flags(lambda r: r["jev"] < 0.5 or r["table"] == "flag"),
        jev_prefers_claim=flags(lambda r: r["jev"] > r["score_reference"]),
        jev_passes_both=flags(
            lambda r: r["type"] != "exact" and min(r["jev"], r["score_reference"]) >= 0.5
        ),
        discrepancies=errors,
    )


def audit():
    directory = B / "results/jev/primary"
    scores = project.rows(directory / "scores.jsonl")
    fields, _ = join()
    by_key = {(f["page"], f["id"]): f for f in fields}
    queries = project.project(B, "primary")
    numeric = [r for _, r in queries]
    rec = ledger.recover(list(directory.glob("*.txt")), numeric, "primary")
    for i, ((k, q), row) in enumerate(zip(queries, scores, strict=True)):
        require(row["index"] == i and row["texts"] == q["texts"] and row["prob_1"] == rec[i])
        f = by_key[tuple(k.split("/", 1))]
        f["consistency"] = dict(zip(row["texts"], rec[i], strict=True))
        f["index"] = i
        require(
            {f["truth"], f["claims"]["ppocr"], f["claims"]["tesseract"]} <= f["consistency"].keys()
        )
    require(len(queries) == len(fields) == len(by_key) == 1402)
    result = dict(timing=times(directory, numeric, "primary"), groups={})
    for n in (2, 3):
        for engines in combinations(ENGINES, n):
            result["groups"]["+".join(engines)] = dict(
                all=group(engines, False, fields), high=group(engines, True, fields)
            )
    source = sha256((directory / "scores.jsonl").read_bytes()).hexdigest()
    cases = {}
    for page, key in [("observatory-25", "r13c06"), ("quarter-18", "r03c08")]:
        f = by_key[page, page + "-" + key]
        top = f["claims"]["ppocr"]
        require(top == f["claims"]["tesseract"] == f["claims"]["vision"])
        cases[page] = dict(
            engine="MiniCPM-OCR Jev",
            model="F16 GGUF, Tinos 48",
            id=f["id"],
            box=f["box"],
            index=f["index"],
            scores_sha256=source,
            claim=top,
            alternative=f["truth"],
            score=f["consistency"][top],
            other=f["consistency"][f["truth"]],
        )
    return result, cases


if __name__ == "__main__":
    result, cases = audit()
    for filename, value in (
        (B / "results/jev/primary/intersections.json", result),
        (B.parent / "src/inkproof/demo/judge.json", cases),
    ):
        payload = (
            json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        )
        if filename.exists():
            require(filename.read_bytes() == payload.encode())
        else:
            filename.write_text(payload)
    print(result["timing"]["calls"], result["timing"]["seconds"])
    for k, v in result["groups"].items():
        print(k, {k: t for k, t in v["high"].items() if k != "discrepancies"})
