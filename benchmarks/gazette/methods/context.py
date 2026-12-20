"""Post-screen dependence checks. Only frozen metadata enter these counts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import json

from prepare import read_records
from source import HOME, require, store


def intersect(a, b):
    return (max(a[0], b[0]) < min(a[2], b[2]) and
            max(a[1], b[1]) < min(a[3], b[3]))


def context(out):
    rows = read_records(out / "sealed/labels.jsonl")
    pairs = defaultdict(list)
    hits, cross = set(), set()
    for r in rows:
        pairs[r["pair_id"]].append(r)
    for a,b in combinations(rows,2):
        if a["scan"] != b["scan"]:
            continue
        if intersect(a["box"], b["box"]):
            hits.update((a["id"], b["id"]))
        if intersect(a["box"], b["line_extrema"]):
            cross.add(a["id"])
        if intersect(b["box"], a["line_extrema"]):
            cross.add(b["id"])
    complete = [p for p in pairs.values() if len(p) == 2]
    exact = [p for p in complete if p[0]["digits"] == p[1]["digits"]]
    def profile(groups):
        require(all(a["scan"] == b["scan"] for a, b in groups), "Cross-image pair")
        return {
            "pairs":len(groups),
            "spreads":len({a["scan"] for a,b in groups}),
            "distinct_sequences":len({r["digits"] for p in groups for r in p}),
            "same_table":sum(a["table"] == b["table"] for a,b in groups),
            "same_table_row":sum((a["table"],a["row"]) == (b["table"],b["row"]) for a,b in groups),
            "same_table_column":sum((a["table"],a["column"]) == (b["table"],b["column"])
                                    for a,b in groups),
            "overlap_partner":sum(intersect(a["box"], b["box"]) for a,b in groups),
            "both_clear_of_other_crops":sum(all(r["id"] not in hits for r in p) for p in groups),
            "both_clear_of_other_line_extrema":sum(all(r["id"] not in cross for r in p)
                                                   for p in groups),
            "same_boundary_flags":sum(set(a["flags"]) == set(b["flags"]) for a,b in groups),
            "same_rule_presence":sum(("r" in a["flags"]) == ("r" in b["flags"]) for a,b in groups),
            "neither_boundary_flagged":sum(not (a["flags"] or b["flags"]) for a,b in groups),
            "neither_boundary_flagged_nor_intersecting":sum(
                all(not r["flags"] and r["id"] not in hits for r in p) for p in groups
            ),
            "pairs_by_digit_count":Counter(str(a["n_digits"]) for a,b in groups),
        }
    counts = {
        "status":"Post-screen geometry summary. No sample or decision changed.",
        "fields":len(rows), "overlapping_fields":len(hits), "intersecting_line_extrema":len(cross),
        "boundary_flags":Counter("".join(sorted(r["flags"])) or "none" for r in rows),
        "no_boundary_flags_or_overlap":sum(not r["flags"] and r["id"] not in hits for r in rows),
        "complete_pairs":profile(complete), "equal_digits_pairs":profile(exact),
    }
    store(out / "reports/context.json", json.dumps(counts, indent=2, sort_keys=True) + "\n")
    print(json.dumps(counts, indent=2, sort_keys=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HOME)
    context(parser.parse_args().out)
