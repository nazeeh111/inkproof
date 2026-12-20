"""Join frozen observations to the original readings. Preserve the entire draw."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
import gzip
import json
from fractions import Fraction

from sample import require, overlap, visual_decision, FLAGS
from references import ROOT, records
from lock import check_or_write, verify, jsonl, pretty
from observe import file_name, parse
from prepare import FROZEN


def selected_rows():
    with gzip.open(ROOT/"sealed/draw.jsonl.gz","rt",encoding="utf8") as stream:
        return [json.loads(l) for l in stream]


def notes():
    responses = {}
    for r in records(ROOT/"sealed/sheets.jsonl"):
        k = r["sheet"]
        words = parse((ROOT/file_name(k)).read_text(encoding="utf8"), r["slots"])
        for j,token in enumerate(words,1):
            responses[k,j] = token
    return responses


def count(rows,key):
    return Counter(str(r[key]) for r in rows)


def overview(rows):
    return dict(fields=len(rows),scans=len({r["scan"] for r in rows}),
        by_scan=count(rows,"scan"),by_status=count(rows,"screen"),by_length=count(rows,"n_digits"),
        by_mark_index=count(rows,"mark"),by_reference_symbol=count(rows,"symbol"),
        by_stratum=count(rows,"stratum"),by_flags=count(rows,"flags"),
        flag_counts={flag:sum(flag in r["flags"] for r in rows) for flag in FLAGS},
        symbol_only_disagreement=sum(r["equivalent"] and not r["literal_match"] for r in rows),
        earlier_pixel_matches=sum(r["earlier_pixel_duplicate"] for r in rows),
        distinct_pixel_hashes=len({r["pixels_sha256"] for r in rows}),
        new_areas_intersecting_other_draws=sum(r["intersects_new_count"]>0 for r in rows))


def finish(create=False):
    verify("BEFORE_SAMPLE.sha256",FROZEN)
    for file in ["BLIND.sha256","DRAW.sha256","OBSERVED.sha256"]:
        verify(file)
    inputs = records(ROOT/"blind/inputs.jsonl")
    rows = sorted(selected_rows(),key=lambda r:r["id"])
    require(len(inputs)==len(rows),"Missing anonymous entry")
    hits = Counter()
    for a,b in combinations(rows,2):
        if a["scan"]==b["scan"] and overlap(a["box"],b["box"]):
            hits[a["id"]] += 1
            hits[b["id"]] += 1
    answers = notes()
    for i,r in zip(inputs,rows):
        require({k:r[k] for k in ("id","image","n_digits")}==i, "Anonymous roster")
        observed = answers.pop((r["sheet"],r["slot"]))
        r.update(visual_decision(r["label"],observed))
        r.update(intersects_new_count=hits[r["id"]])
    require(not answers,"Observation left over")
    design=json.loads((ROOT/"sealed/design.json").read_text())
    population=design["population"]
    details = {}
    for s,N in population.items():
        m=design["allocation"][s]
        require(sum(r["stratum"]==s for r in rows)==m,"Draw size mismatched")
        if N:
            details[s]=dict(N=N,m=m,first_order=[m,N],inverse_weight=[N,m],
                second_order=[m*(m-1),N*(N-1)] if N>1 else None)
    require(sum(Fraction(r["weight_num"],r["weight_den"]) for r in rows)==sum(population.values()),
            "Incorrect sampling weights")
    summary=dict(design=design,strata=details,prior_intersections=sum(bool(r['hits']) for r in rows),
        all_drawn=overview(rows),flag_definitions=FLAGS,
        screened=overview([r for r in rows if r["screened"]]),
        withheld_from_secondary=overview([r for r in rows if not r["screened"]]),
        within_draw_intersection_pairs=sum(hits.values())//2,
        roster_message="All sampled fields remain in the primary roster. Apply screened only for sensitivity.")
    check_or_write("sealed/labels.jsonl",jsonl(rows),create)
    check_or_write("sealed/summary.json",pretty(summary),create)
    print("Frozen reference and every observation verified.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--create",action="store_true")
    finish(p.parse_args().create)
