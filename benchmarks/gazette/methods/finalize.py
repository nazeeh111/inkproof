"""Only after committing all observations, derive the blind catalog and sealed ledger."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import json

from PIL import Image
from prepare import png, read_records
from readings import SHEETS, tokens
from screen import FLAGS, check
from source import HOME, FREEZE, check_seal, digest, jsonl, require, store

SEALS = ["custody/INITIAL_DRAW.sha256", "custody/REVIEW.sha256", "custody/OBSERVED.sha256"]


def table(rows, field):
    return dict(sorted(Counter(str(r[field]) for r in rows).items()))


def count_rows(rows):
    return {"fields": len(rows), "spreads": len({r["scan"] for r in rows}),
            "marked": sum(bool(r["mark"]) for r in rows),
            "plain": sum(not r["mark"] for r in rows),
            "by_digit_count": table(rows, "n_digits"), "by_mark_index": table(rows, "mark"),
            "by_mark_symbol": table(rows, "symbol"), "by_draw": table(rows, "draw"),
            "by_scan": table(rows, "scan"), "by_screen": table(rows, "screen"),
            "distinct_digits": len({r["digits"] for r in rows}),
            "distinct_images": len({r["pixels_sha256"] for r in rows}),
            "flag_counts": {c: sum(c in r["flags"] for r in rows) for c in FLAGS},
            "symbol_only_differences": sum(r["equivalent"] and not r["literal_match"] for r in rows)}


def group_summary(rows):
    pairs = defaultdict(list)
    for r in rows:
        if r["pair_id"]:
            pairs[r["pair_id"]].append(r)
    complete = [(a,b) for pair in pairs.values() if len(pair) == 2 for a,b in [pair]]
    for a,b in complete:
        require(bool(a["mark"]) != bool(b["mark"]), "Incorrect pair")
        require(a["n_digits"] == b["n_digits"], "Pair digit counts")
        if a["draw"].startswith("scan_"):
            require(a["scan"] == b["scan"], "Pair scan mismatch")
            require((a["width"], a["height"]) == (b["width"], b["height"]), "Pair shape mismatch")
        if a["draw"].endswith("_digits"):
            require(a["digits"] == b["digits"], "Pair sequence mismatch")
    same = [(a, b) for a, b in complete if a["digits"] == b["digits"]]
    return {"complete":len(complete), "same_digits":len(same),
            "same_digits_and_scan":sum(a["scan"] == b["scan"] for a,b in same),
            "unique_matched_sequences":len({a["digits"] for a,b in same}),
            "same_scan":sum(a["scan"] == b["scan"] for a,b in complete),
            "matched_scans":len({a["scan"] for a,b in same if a["scan"] == b["scan"]}),
            "singleton_members":sum(len(p) == 1 for p in pairs.values())}


def finalize(out):
    check_seal("custody/BEFORE_TEST.sha256", FREEZE)
    for path in SEALS:
        check_seal(path)
    src = out / "source_audit"
    for filename in ("draw.jsonl", "scans.jsonl", "counts.json", "cells.jsonl",
                     "pixels.jsonl", "images.jsonl"):
        require((src / filename).read_bytes() == (HOME / "source_audit" / filename).read_bytes(),
                f"Source replay mismatch {filename}")
    obs = {}
    for sheet in range(1, SHEETS + 1):
        data = (HOME / f"review/readings/{sheet:02}.txt").read_text(encoding="utf-8")
        for slot, token in enumerate(tokens(data), 1):
            obs[sheet, slot] = token
    selected = read_records(src / "draw.jsonl")
    scans = {r["scan"]: r for r in read_records(src / "images.jsonl")}
    pics = {r["id"]:r for r in read_records(src / "pixels.jsonl")}
    require(len(selected) == len(pics) == len(obs), "Incomplete drawing")
    blind, kept, excluded = [], [], []
    for r in sorted(selected, key=lambda x: x["id"]):
        ident = r["id"]
        reading = obs.pop((r["sheet"], r["slot"]))
        r.update(check(r, reading))
        r.update(pics[ident])
        r["scan_sha256"] = scans[r["scan"]]["sha256"]
        crop_path = out / "review/crops" / f"{ident}.png"
        raw = crop_path.read_bytes()
        require(digest(raw) == r["png_sha256"], "Mismatched review crop")
        with Image.open(crop_path) as im:
            require(im.mode == "L" and im.size == (r["width"], r["height"]), "Crop geometry")
            require(digest(im.tobytes()) == r["pixels_sha256"], "Image differs")
            stripped = png(Image.frombytes("L", im.size, im.tobytes()))
        if r["screen"] == "retain":
            kept.append(r)
            r["blind_png_sha256"] = digest(stripped)
            rel = f"images/{ident}.png"
            store(out / "blind" / rel, stripped)
            blind.append({"id":ident, "n_digits":r["n_digits"], "image":rel})
        else:
            excluded.append(r)
    require(not obs, "Unconsumed observation")
    require(sorted(x.name for x in (out/"blind/images").iterdir()) ==
            [x["id"]+".png" for x in blind], "Unexpected file in blind images")
    store(out / "blind/inputs.jsonl", jsonl(blind))
    store(out / "sealed/labels.jsonl", jsonl(kept))
    store(out / "sealed/withheld.jsonl", jsonl(excluded))
    store(out / "sealed/annotations.jsonl", jsonl(selected))
    report = {"draw":count_rows(selected), "retain":count_rows(kept),
              "excluded":count_rows(excluded), "pairs_drawn":group_summary(selected),
              "pairs_retained":group_summary(kept), "flag_meaning":FLAGS,
              "hashes":{"inputs":digest(jsonl(blind)), "labels":digest(jsonl(kept)),
                        "annotations":digest(jsonl(selected)),
                        "review_commitments":{p:digest((HOME / p).read_bytes()) for p in SEALS}},
              "image_sources":len(scans), "original_image_bytes":sum(r["size"] for r in scans.values()),
              "unique_scan_digests":len({r["sha256"] for r in scans.values()})}
    store(out / "sealed/summary.json", json.dumps(report, sort_keys=True, indent=2) + "\n")
    for k in ("draw", "retain", "excluded"):
        print(k, {f:report[k][f] for f in ("fields","marked","plain","spreads","distinct_images")})
    print("Intact pairs", report["pairs_retained"])
    print("Blind catalog SHA-256", report["hashes"]["inputs"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=HOME, type=Path)
    finalize(parser.parse_args().out)
