"""Operational test for the second, table-oriented profile.

See FOLLOWUP.md. Kept separate from the frozen study. Intrinsic document
geometry is allowed. No labels, OCR scores, roles, rival strings or markup
may reach the inference functions. Never overwrites a completed run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof import audit, verify

from .study.analyze import save
from .study.metrics import calls, group, ranking, resample
from .study.run import _lookup, captured
from .trials import controlled, read_corpus

ROOT = Path(__file__).resolve().parents[1]
FRESH = "1fc5d7a41631a47439e5053d19cfac8ea663ed396c2a5f1ef6abe37f204c0a54"
PINS = ROOT / "benchmarks/followup-lock.json"
ARMS = {
    "controlled": ["visual", "table", "no_additional_digits", "no_points"],
    "ppocr": ["visual", "table"],
    "tesseract": ["visual", "table"],
    "clean": ["visual", "table"],
    "omission": ["visual", "table", "row", "gap"],
}
SETTINGS = {
    "table": {},
    "no_additional_digits": {"replicated": False},
    "no_points": {"points": "off"},
    "gap": {"points": "gap"},
    "row": {"points": "row"},
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins():
    files = [
        *[
            ROOT / "src/inkproof" / (name + ".py")
            for name in (
                "__init__",
                "atlas",
                "audit",
                "borders",
                "claims",
                "comparison",
                "duel",
                "engine",
                "lattice",
                "layout",
                "numeric",
                "page_glyph",
                "points",
                "raster",
                "report",
                "segments",
                "source",
                "text",
                "window",
                "witness",
            )
        ],
        ROOT / "benchmarks/FOLLOWUP.md",
        ROOT / "benchmarks/followup.py",
        ROOT / "benchmarks/study/run.py",
        ROOT / "benchmarks/study/analyze.py",
        ROOT / "benchmarks/study/metrics.py",
        ROOT / "benchmarks/study/prepare.py",
        ROOT / "benchmarks/trials.py",
        ROOT / "benchmarks/freeze.json",
        ROOT / "benchmarks/extractors/recognize.py",
        ROOT / "benchmarks/extractors/tesseract.cjs",
        ROOT / "benchmarks/extractors/fetch_models.py",
        *sorted((ROOT / "src/inkproof/assets").glob("*.ttf")),
    ]
    return {str(f.relative_to(ROOT)): sha(f) for f in files}


def pin_check():
    expected = json.loads(PINS.read_text())
    current = pins()
    if current != expected:
        raise ValueError(
            "Follow-up implementation drift: "
            + ", ".join(
                k for k in set(current) | set(expected) if current.get(k) != expected.get(k)
            )
        )


def omission(text):
    for group_name, glyphs in (("point", ".·"), ("comma", ","), ("sign", "+-−")):
        for i, c in enumerate(text):
            if c in glyphs:
                return text[:i] + text[i + 1 :], group_name, c
    return text, "none", None


def measure(gray, claims, method):
    opts = {"embed": False, "detail": False, "check_edges": False, "coverage": False}
    if any(set(w) != {"id", "box", "text"} for w in claims):
        raise ValueError("Extra inputs to the verifier")
    wall, cpu = perf_counter(), process_time()
    if method == "visual":
        result = verify(gray, claims, **opts)
    else:
        result = audit(gray, claims, **opts, **SETTINGS[method])
    timing = {"fields": len(claims), "cpu_s": process_time() - cpu, "wall_s": perf_counter() - wall}
    findings = {}
    for item in result.findings:
        ev = item["evidence"]
        key = item["ids"][0]
        if key in findings:
            raise ValueError("Duplicate observation")
        findings[key] = dict(
            status=item["status"],
            suggestion=item["suggestion"],
            score=ev.get("review_score", 0),
            proposal=ev.get("proposal"),
            kind=item["kind"],
            masked="forecast" in ev,
            flags=ev.get("warnings", []),
        )
    if findings.keys() != {w["id"] for w in claims}:
        raise ValueError("Lost a field")
    return findings, timing


def collect(catalog, captures, output, exploratory=False):
    pin_check()
    if (sha(catalog) == FRESH) == exploratory:
        raise ValueError("Use the predeclared catalog, or --exploratory for earlier cohorts only")
    cv2.setNumThreads(1)
    readers = {
        engine: captured(captures / (engine + ".jsonl"), engine)
        for engine in ("ppocr", "tesseract")
    }
    pages = list(read_corpus(catalog))
    if not all({p["id"] for p in pages} == book.keys() for book in readers.values()):
        raise ValueError("Mismatched OCR page sets")
    stamp = {
        "catalog": sha(catalog),
        "code": sha(PINS),
        "captures": {k: sha(captures / (k + ".jsonl")) for k in readers},
        "exploratory": exploratory,
        "python": platform.python_version(),
        "os": platform.system(),
        "arch": platform.machine(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
    }
    output.mkdir(exist_ok=True, parents=True)
    signature = output / "inputs.json"
    if signature.exists() and json.loads(signature.read_text()) != stamp:
        raise ValueError("Cannot combine captures or runtimes")
    if (output / "fields.jsonl").exists():
        raise ValueError("Choose a fresh destination")
    save(signature, stamp)
    parts = output / ".pages"
    parts.mkdir(exist_ok=True)
    times = {}
    combined = []
    exclusions = []
    for n, p in enumerate(pages):
        page_id = p["id"]
        qfile = parts / (str(n) + ".json")
        cases = controlled(p)
        exclusions.extend(
            [[page_id, w["id"]] for w in p["words"] if w["id"] not in {t["id"] for t in cases}]
        )
        if not cases:
            continue
        if qfile.exists():
            obj = json.loads(qfile.read_text())
            if (
                obj["id"] != page_id
                or obj["digest"] != p["sha256"]
                or len(obj["fields"]) != len(cases)
            ):
                raise ValueError("Damaged checkpoint")
            times[page_id] = obj["timings"]
            combined.extend(obj["fields"])
            continue
        with Image.open(catalog.parent / p["image"]) as image:
            gray = np.array(image.convert("L"))
        pp, ts = (_lookup(readers[k], p) for k in ("ppocr", "tesseract"))
        rows = []
        for c in cases:
            i = c["id"]
            changed, kind, char = omission(c["truth"])
            claims = {
                "controlled": c["claim"],
                "clean": c["truth"],
                "omission": changed,
                "ppocr": pp[i]["text"],
                "tesseract": ts[i]["text"],
            }
            confidences = {k: o["confidence"] for k, o in (("ppocr", pp[i]), ("tesseract", ts[i]))}
            minimum = min(pp[i]["glyph_scores"], default=0.0)
            if any(len(v) > 128 or any(ord(z) < 32 for z in v) for v in claims.values()):
                raise ValueError("OCR claim outside input bounds. Record and address the failure.")
            rows.append(
                dict(
                    page=page_id,
                    family=p["family"],
                    id=i,
                    box=c["box"],
                    truth=c["truth"],
                    alteration=c["kind"],
                    removed=char,
                    removal_type=kind,
                    claims=claims,
                    confidence=confidences,
                    weakest=minimum,
                    results={},
                )
            )
        times[page_id] = {}
        for track, methods in ARMS.items():
            submitted = [dict(id=v["id"], box=v["box"], text=v["claims"][track]) for v in rows]
            for method in methods:
                fields, elapsed = measure(gray, submitted, method)
                times[page_id][track + "/" + method] = elapsed
                for row in rows:
                    row["results"].setdefault(track, {})[method] = fields[row["id"]]
        tmp = qfile.with_suffix(".part")
        save(tmp, {"id": page_id, "digest": p["sha256"], "fields": rows, "timings": times[page_id]})
        tmp.rename(qfile)
        combined.extend(rows)
        print(page_id, len(rows), "fields, all arms", flush=True)
    path = output / "fields.jsonl"
    with path.open("x", encoding="utf8") as sink:
        for row in combined:
            sink.write(
                json.dumps(
                    row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                )
                + "\n"
            )
    save(
        output / "runtime.json",
        dict(
            **stamp,
            timings=times,
            exclusions=exclusions,
            fields=len(combined),
            field_sha256=sha(path),
        ),
    )


def _status(row, track, model):
    val = row["results"][track][model]
    return dict(**val, truth=row["truth"], claim=row["claims"][track])


def _scores(row, track):
    from .trials import NUMERIC

    text = row["claims"][track]
    cf = row["confidence"]
    scores = {name: v["score"] for name, v in row["results"][track].items()}
    if track == "controlled":
        for engine in ("ppocr", "tesseract"):
            scores[engine] = (cf[engine] or 0) * (1 if text != row["claims"][engine] else -1)
        scores["sum"] = scores["ppocr"] + scores["tesseract"]
    if track in ("ppocr", "tesseract"):
        other = "ppocr" if track == "tesseract" else "tesseract"
        scores.update(
            uncertainty=1 - (cf[track] or 0),
            disagree=int(text != row["claims"][other]),
            grammar=int(not NUMERIC.fullmatch(text)),
            weakest=1 - row["weakest"],
            other_reader=(cf[other] or 0) * (1 if text != row["claims"][other] else -1),
        )
    return scores


def _summarize(rows, track):
    if not rows:
        return {"n": 0}
    values = [_scores(r, track) for r in rows]
    bad = [r["truth"] != r["claims"][track] for r in rows]
    result = {"n": len(rows), "errors": sum(bad)}
    for model in values[0]:
        d = ranking(bad, [v[model] for v in values])
        if model in ARMS[track]:
            decisions = [_status(r, track, model) for r in rows]
            d.update(calls(decisions))
            d["point_flags"] = sum(
                z["kind"] == "point" and z["status"] == "flag" for z in decisions
            )
            d["point_true_flags"] = sum(
                z["kind"] == "point" and z["status"] == "flag" and z["truth"] != z["claim"]
                for z in decisions
            )
            d["withheld_cell_flags"] = sum(z["masked"] for z in decisions)
            d["point_exact"] = sum(
                z["kind"] == "point" and z["proposal"] == z["truth"] for z in decisions
            )
        result[model] = d
    return result


def section(rows, intervals=False):
    from .trials import NUMERIC

    sides = {k: _summarize(rows, k) for k in ("controlled", "clean", "ppocr", "tesseract")}
    common = [
        r for r in rows if r["claims"]["ppocr"] and r["claims"]["ppocr"] == r["claims"]["tesseract"]
    ]
    high = [r for r in common if min(v or 0 for v in r["confidence"].values()) >= 0.9]
    for label, subset in (
        ("agreement", common),
        ("high", high),
        ("valid", [r for r in common if NUMERIC.fullmatch(r["claims"]["ppocr"])]),
        ("high_valid", [r for r in high if NUMERIC.fullmatch(r["claims"]["ppocr"])]),
    ):
        sides[label] = _summarize(subset, "ppocr")
    paired = {}
    for group_name in ["point", ".", "·", "comma", "sign"]:
        subset = [r for r in rows if group_name in (r["removal_type"], r["removed"])]
        paired[group_name] = {
            "omitted": _summarize(subset, "omission"),
            "intact": _summarize(subset, "clean"),
        }
    sides["paired"] = paired
    if intervals and len(set(r["page"] for r in rows)) >= 2:
        items = []
        for r in rows:
            scores = _scores(r, "controlled")
            scores["inkproof"] = scores.pop("table")
            items.append(
                {**_status(r, "controlled", "table"), "scores": scores, "family": r["page"]}
            )
        sides["page_sensitivity"] = resample(
            items, list(items[0]["scores"]), competitors=("ppocr", "tesseract", "visual", "sum")
        )
    return sides


def report(path):
    runtime = json.loads((path / "runtime.json").read_text())
    if runtime["field_sha256"] != sha(path / "fields.jsonl"):
        raise ValueError("Ledger drift")
    rows = list(map(json.loads, (path / "fields.jsonl").read_bytes().splitlines()))
    if len(rows) != runtime["fields"] or len({(r["id"], r["page"]) for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate fields")
    families = {k: section(items) for k, items in group(rows, lambda r: r["family"]).items()}
    all_rows = section(rows, intervals=True)
    m = all_rows["controlled"]["table"]
    pairs = all_rows["paired"]["point"]
    agree = all_rows["agreement"]
    targets = {
        "ranking": m["ap"] >= 0.9
        and len(families) >= 2
        and all(
            f["controlled"]["table"]["ap"] > f["controlled"]["visual"]["ap"]
            for f in families.values()
        ),
        "alert": (m["precision"] or 0) >= 0.98
        and (m["recall"] or 0) >= 0.70
        and (m["false_correction_rate"] or 0) <= 0.005,
        "selective": m["coverage"] >= 0.50 and (m["selective_accuracy"] or 0) >= 0.99,
        "punctuation": None
        if pairs["omitted"]["n"] < 50
        else pairs["omitted"]["table"]["recall"] >= 0.60
        and pairs["intact"]["table"]["false_flags"] / pairs["intact"]["n"] <= 0.01,
        "agreement": None
        if agree.get("errors", 0) < 30
        else (agree["table"]["precision"] or 0) >= 0.95 and agree["table"]["recall"] >= 0.50,
    }
    costs = {
        k: {
            name: sum(e[k][name] for e in runtime["timings"].values())
            for name in ("fields", "wall_s", "cpu_s")
        }
        for k in next(iter(runtime["timings"].values()))
    }
    return {
        "all": all_rows,
        "by_series": families,
        "criteria": targets,
        "exploratory": runtime["exploratory"],
        "time": costs,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="op", required=True)
    cmd = sub.add_parser("run")
    cmd.add_argument("catalog", type=Path)
    cmd.add_argument("captures", type=Path)
    cmd.add_argument("output", type=Path)
    cmd.add_argument("--exploratory", action="store_true")
    prep = sub.add_parser("lock")
    prep.add_argument("--record", action="store_true")
    summary = sub.add_parser("report")
    summary.add_argument("folder", type=Path)
    args = ap.parse_args()
    if args.op == "lock":
        if args.record:
            with PINS.open("x") as out:
                out.write(json.dumps(pins(), sort_keys=True, indent=2) + "\n")
        pin_check()
        print("Follow-up freeze", sha(PINS))
    elif args.op == "run":
        collect(args.catalog, args.captures, args.output, args.exploratory)
        save(args.output / "metrics.json", report(args.output))
    else:
        save(args.folder / "metrics.json", report(args.folder))
