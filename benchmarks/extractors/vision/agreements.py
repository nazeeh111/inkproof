"""Retrospective intersections, including the negative agreements and missed cases."""

import json
from itertools import combinations

from .evaluate import BENCHMARKS, RELEASE, evaluate, load, require

SOURCE = BENCHMARKS / "results/vision"
PROFILE = BENCHMARKS / "results/profile-primary/fields.jsonl"
ENGINES = ("ppocr", "tesseract", "vision")


def join():
    declared = json.loads((SOURCE / "metrics.json").read_bytes())
    observed = evaluate(SOURCE / "primary.jsonl", dev=SOURCE / "dev.jsonl")
    require(observed == declared, "Raw reads do not reproduce the word benchmark")
    pages, _ = load(BENCHMARKS / RELEASE["corpus"][0])
    readings = {name: load(BENCHMARKS / RELEASE[name][0])[0] for name in ENGINES[:-1]}
    readings["vision"] = load(SOURCE / "primary.jsonl")[0]
    fields, h = load(PROFILE)
    index = {(f["page"], f["id"]): f for f in fields}
    require(
        len(fields) == len(index) == declared["pooled"]["fields"],
        "Incomplete or duplicate decisions",
    )
    for i, p in enumerate(pages):
        for j, w in enumerate(p["words"]):
            f = index.pop((p["id"], w["id"]))
            require(f["box"] == w["box"] and f["truth"] == w["text"], "Different crop or reference")
            for e in ENGINES:
                read = readings[e][i]["words"][j]
                if e == "vision":
                    f["claims"][e] = read["text"]
                    f["confidence"][e] = read["confidence"]
                else:
                    require(
                        (read["text"], read["confidence"]) == (f["claims"][e], f["confidence"][e]),
                        "Claim or score does not match the original capture",
                    )
    require(not index, "Extra claim")
    return fields, {**declared["sha256"], "table_ledger": h}


def summarize(fields, engines, high):
    rows = [
        f
        for f in fields
        if f["claims"][engines[0]].strip()
        and len({f["claims"][e] for e in engines}) == 1
        and (not high or all((f["confidence"][e] or 0) >= 0.90 for e in engines))
    ]
    # When PP is unavailable, score the saved Tesseract submission. Agreement
    # at one position need not mean agreement on the rest of the page.
    track = engines[0]
    refs = []
    for f in rows:
        value = f["claims"][track]
        refs.append(
            dict(
                page=f["page"],
                id=f["id"],
                text=value,
                truth=f["truth"],
                score={e: f["confidence"][e] for e in engines},
                results=f["results"][track],
            )
        )
    errors = [r for r in refs if r["truth"] != r["text"]]

    def metrics(method):
        alarm = [r for r in refs if r["results"][method]["status"] == "flag"]
        detected = [r for r in errors if r["results"][method]["status"] == "flag"]
        return dict(
            true_flags=len(detected),
            false_flags=len(alarm) - len(detected),
            exact_alternatives=sum(
                r["results"][method]["proposal"] == r["truth"] for r in detected
            ),
            suggestions=sum(r["results"][method]["suggestion"] is not None for r in alarm),
            wrong_suggestions=sum(
                r["results"][method]["suggestion"] not in (None, r["truth"]) for r in alarm
            ),
            wrong_supports=sum(r["results"][method]["status"] == "supported" for r in errors),
        )

    def normalize(s):
        return s.replace(" ", "").replace("·", ".")

    return dict(
        fields=len(rows),
        literal_errors=len(errors),
        remaining_without_spaces=sum(
            r["truth"].replace(" ", "") != r["text"].replace(" ", "") for r in errors
        ),
        remaining_without_spaces_or_point_height=sum(
            normalize(r["truth"]) != normalize(r["text"]) for r in errors
        ),
        submission=track,
        visual=metrics("visual"),
        table=metrics("table"),
        discrepancies=errors,
    )


def agreement_report():
    fields, hashes = join()
    groups = [*combinations(ENGINES, 2), ENGINES]
    return dict(
        sha256=hashes,
        groups={
            "+".join(keys): {
                name: summarize(fields, keys, high)
                for name, high in (("all", False), ("high", True))
            }
            for keys in groups
        },
    )


if __name__ == "__main__":
    print(json.dumps(agreement_report(), ensure_ascii=False, allow_nan=False, indent=2))
