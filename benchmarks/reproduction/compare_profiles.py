"""Compare full table-profile runs across environments. Nothing is overwritten."""

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from .table import ARMS, B


def ledger(folder):
    path = folder / "fields.jsonl"
    payload = path.read_bytes()
    rows = list(map(json.loads, payload.splitlines()))
    meta = json.loads((folder / "runtime.json").read_bytes())
    assert len(rows) == meta["fields"], "Wrong field count"
    assert hashlib.sha256(payload).hexdigest() == meta["field_sha256"], "Ledger changed"
    return rows, meta


def compare(first, second):
    old, a = ledger(first)
    new, b = ledger(second)
    for key in ("catalog", "code", "captures", "exclusions", "fields", "exploratory"):
        assert a[key] == b[key], f"Unmatched inputs: {key}"
    changes = []
    counts = Counter()
    scores = []
    for r, s in zip(old, new, strict=True):
        left, right = r.pop("results"), s.pop("results")
        assert r == s and left.keys() == right.keys() == ARMS.keys()
        for track, methods in ARMS.items():
            assert left[track].keys() == right[track].keys() == set(methods)
            for method in methods:
                u, v = left[track][method], right[track][method]
                assert u.keys() == v.keys()
                if u == v:
                    continue
                changed = sorted(k for k in u if u[k] != v[k])
                counts.update(changed)
                if "score" in changed:
                    scores.append(abs(u["score"] - v["score"]))
                if any(k != "score" for k in changed):
                    changes.append([r["page"], r["id"], track, method, changed])
    summary = json.loads((second / "metrics.json").read_bytes())
    base = dict(
        fields=len(old),
        comparisons=len(old) * sum(map(len, ARMS.values())),
        reference=a["field_sha256"],
        replica=b["field_sha256"],
        architecture=b["arch"],
        system=b["os"],
        differences=dict(counts),
        max_abs_score_difference=max(scores, default=0),
        discrete_changes=len(changes),
        first_20=changes[:20],
        criteria=summary["criteria"],
        table_ap=summary["all"]["controlled"]["table"]["ap"],
        timing=summary["time"]["controlled/table"],
    )
    return base


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("replica", type=Path, help="Directory with new runs grouped by cohort")
    ap.add_argument("--reference", type=Path, default=B / "results")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    names = [
        name
        for name in ("engineering", "profile-primary", "profile-receipts", "profile-sheets")
        if (args.reference / name / "metrics.json").is_file()
    ]
    if not names or names[0] != "engineering":
        raise ValueError("Missing prospective reference ledger")
    out = {name: compare(args.reference / name, args.replica / name) for name in names}
    print(json.dumps(out, sort_keys=True, allow_nan=False))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for name, payload in out.items():
            print(
                f"::notice title={name}::"
                + json.dumps({name: payload}, sort_keys=True, allow_nan=False)
            )
    if args.strict and any(s["discrete_changes"] for s in out.values()):
        raise SystemExit(2)
