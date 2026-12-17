"""Collect field-level observations before metric aggregation.

Only the pixels, field IDs, rectangles and a single claimed literal per box
reach the engine. Closed choice and ground-truth lookup are separate operations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import sys
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
import PIL
from PIL import Image

from inkproof import __version__, verify
from inkproof.atlas import Field, fit
from inkproof.duel import compare_field
from inkproof.raster import FACES, bounds, discrepancy, normalize, render_word
from inkproof.segments import segment

from ..development.scan_projection import resolve, scores
from ..trials import controlled, read_corpus


def captured(path, engine):
    results = {}
    for row in map(json.loads, Path(path).read_text().splitlines()):
        if row["engine"] != engine or row["id"] in results:
            raise ValueError("Duplicate page or wrong OCR adapter")
        data = {w["id"]: w for w in row["words"]}
        if len(data) != len(row["words"]):
            raise ValueError("Duplicate recognition IDs")
        results[row["id"]] = row["sha256"], data
    return results


def _lookup(results, page):
    sha, items = results[page["id"]]
    if sha != page["sha256"] or items.keys() != {w["id"] for w in page["words"]}:
        raise ValueError("Capture does not match the specified source and word IDs")
    return items


def absolute_baselines(patch, text):
    """Each absolute metric can select its own best face from the bank.

    Includes a component-level overlap/Chamfer proxy, not a third-party run.
    """
    ink, _, _ = normalize(patch)
    rect = bounds(ink >= 0.47)
    if rect is None:
        return {"residual": 1.0, "jaccard": 1.0, "overlap_chamfer": 1.0, "one_font": 1.0}
    values = []
    for face in FACES:
        model = render_word(text, face, ink.shape, rect)
        values.append(discrepancy(ink, model))
    return {
        **{k: min(d[k] for d in values) for k in ("residual", "jaccard", "overlap_chamfer")},
        "one_font": values[0]["residual"],
    }


def _views(gray, words, *, adapt=True):
    results = verify(gray, words, check_edges=False, adapt=adapt, detail=False, embed=False)
    return {f["ids"][0]: f for f in results.findings}


def _sensitivity(words, shape):
    out = []
    for word in words:
        x, y, r, b = word["box"]
        out.append(
            dict(
                word, box=[max(0, x - 1), max(0, y - 1), min(shape[1], r + 1), min(shape[0], b + 1)]
            )
        )
    return out


def _summary(out):
    e = out["evidence"]
    cmp = e.get("comparison", {})
    return {
        "status": out["status"],
        "suggestion": out["suggestion"],
        "score": e.get("review_score", 0.0),
        "proposal": e.get("proposal"),
        "height": e.get("height"),
        "warnings": e.get("warnings", []),
        "flip": cmp.get("flip_pixels"),
        "stable": cmp.get("stable"),
        "region": cmp.get("box"),
        "gap": cmp.get("probes", {}).get("nominal"),
    }


def _ocr_score(rec, text):
    confidence = rec["confidence"]
    conf = 0.0 if confidence is None else float(confidence)
    if not 0 <= conf <= 1:
        raise ValueError("Invalid confidence")
    return (1 if rec["text"] != text else -1) * conf


def _lda(fields):
    """Auxiliary discriminant and bounded reranking, both blind to input text."""
    pairs = [(f, k, m) for f in fields for k, m in enumerate(f.strip.marks) if k in f.readings]
    if not pairs:
        return {}
    all_samples = np.stack([m.sample for _, _, m in pairs])
    aspect = np.array([m.aspect for _, _, m in pairs])
    heights = np.array([m.height for _, _, m in pairs])
    prior = np.stack([f.readings[k].costs for f, k, _ in pairs])
    raw = scores(all_samples, aspect)
    revised, _ = resolve(prior, all_samples, aspect, heights)
    mapping = {
        (f.key, k): (str(raw[i].argmin()), str(revised[i].argmin()))
        for i, (f, k, _) in enumerate(pairs)
    }
    result = {}
    for field in fields:
        out = [
            mapping.get((field.key, i), (m.kind, m.kind)) for i, m in enumerate(field.strip.marks)
        ]
        result[field.key] = ["".join(value[i] for value in out) for i in range(2)]
    return result


def _fixed_box_trials(page, gray, pp, ts, *, complete=True):
    cases = controlled(page)
    if not cases:
        raise ValueError("No eligible controlled cases on " + page["id"])
    claims = [dict(id=t["id"], box=t["box"], text=t["claim"]) for t in cases]
    start = perf_counter(), process_time()
    main = _views(gray, claims)
    timing = {
        "wall_s": perf_counter() - start[0],
        "cpu_s": process_time() - start[1],
        "n": len(claims),
    }
    noadapt = _views(gray, claims, adapt=False)
    jitter = _views(gray, _sensitivity(claims, gray.shape))
    crops = {}
    fields = []
    for word in claims:
        x, y, r, b = word["box"]
        crop = gray[y:b, x:r]
        crops[word["id"]] = crop
        fields.append(Field(1, word["id"], tuple(word["box"]), segment(crop)))
    fit(fields)
    lda = _lda(fields)
    rows = []
    for t, f in zip(cases, fields, strict=True):
        key = f.key
        ev = main[key]["evidence"]
        old = noadapt[key]["evidence"]
        outcome = _summary(main[key])
        claim = t["claim"]
        p = _ocr_score(pp[key], claim)
        q = _ocr_score(ts[key], claim)
        alternatives = ev.get("ranking", [])
        margin = 0.0
        if len(alternatives) >= 2:
            margin = next(it["cost"] for it in alternatives if it["text"] == claim) - min(
                it["cost"] for it in alternatives if it["text"] != claim
            )
        other = lda.get(key, ["", ""])
        compare_scores = {
            "inkproof": outcome["score"],
            "no_adaptation": old.get("review_score", 0.0),
            "margin": margin,
            "raw_mismatch": int(outcome["proposal"] != claim),
            "discriminant": int(other[0] != claim),
            "bounded": int(other[1] != claim),
            "template_only": int(ev.get("generic") != claim),
            "ppocr": p,
            "tesseract": q,
            "ocr_sum": p + q,
            "pair_disagreement": int(pp[key]["text"] != ts[key]["text"]),
            "sse_contrast": ev.get("comparison", {}).get("scale", 0.0),
        }
        if complete:
            compare_scores.update(absolute_baselines(crops[key], claim))
        # Compare only the nominated pair, in pseudorandom order. No oracle
        # alternatives were given to any of the preceding detection runs.
        first = hashlib.sha256((page["id"] + "/" + key).encode()).digest()[0] % 2
        offered = (t["truth"], t["foil"])[:: 1 - 2 * first]
        contest = compare_field(f, crops[key], *offered, detail=False)
        correct_sign = -1 if first == 0 else 1
        rows.append(
            {
                **t,
                **outcome,
                "scores": {k: round(float(v), 8) for k, v in compare_scores.items()},
                "closed_strict": contest["preference"] == correct_sign,
                "closed_tie": contest["preference"] == 0,
                "closed_decision": contest["status"] != "abstain",
                "closed_first": offered[0],
                "closed_gap": contest.get("probes", {}).get("nominal"),
                "shifted_status": jitter[key]["status"],
                "shifted_suggestion": jitter[key]["suggestion"],
                "unadapted_status": noadapt[key]["status"],
                "unadapted_suggestion": noadapt[key]["suggestion"],
                "projection": other[0],
                "bounded_reading": other[1],
            }
        )
    return rows, timing


def _natural(page, gray, target, rival):
    words = [
        {"id": w["id"], "box": w["box"], "text": target[w["id"]]["text"]} for w in page["words"]
    ]
    findings = _views(gray, words)
    rows = []
    for w in page["words"]:
        key = w["id"]
        a, b = target[key], rival[key]
        truth, claim = w["text"], a["text"]
        outcome = _summary(findings[key])
        confidence = float(a["confidence"] or 0.0)
        rival_conf = float(b["confidence"] or 0.0)
        both = bool(claim) and claim == b["text"]
        rows.append(
            {
                "id": key,
                "box": w["box"],
                "truth": truth,
                "claim": claim,
                **outcome,
                "other": b["text"],
                "agreed": both,
                "high": both and min(confidence, rival_conf) >= 0.90,
                "confidence": a["confidence"],
                "other_confidence": b["confidence"],
                "scores": {
                    "inkproof": outcome["score"],
                    "uncertainty": 1 - confidence,
                    "other_reader": _ocr_score(b, claim),
                    "disagreement": int(claim != b["text"]),
                    "pooled_uncertainty": 1 - min(confidence, rival_conf),
                },
            }
        )
    return rows


def run(catalog, ppocr, tesseract, directory, *, natural=True, complete=True):
    cv2.setNumThreads(1)
    directory.mkdir(parents=True, exist_ok=True)
    a, b = captured(ppocr, "ppocr"), captured(tesseract, "tesseract")
    count = 0
    timing = {}
    with (directory / "fields.jsonl").open("w", encoding="utf-8") as out:
        for page in read_corpus(catalog):
            with Image.open(catalog.parent / page["image"]) as im:
                gray = np.array(im.convert("L"))
            pp, ts = _lookup(a, page), _lookup(b, page)
            trials, elapsed = _fixed_box_trials(page, gray, pp, ts, complete=complete)
            timing[page["id"]] = elapsed
            records = {"controlled": trials}
            if natural:
                records["ppocr"] = _natural(page, gray, pp, ts)
                records["tesseract"] = _natural(page, gray, ts, pp)
            for track, items in records.items():
                for result in items:
                    row = dict(
                        page=page["id"],
                        family=page["family"],
                        condition=page.get("condition", page.get("kind", "other")),
                        track=track,
                        **result,
                    )
                    out.write(
                        json.dumps(
                            row,
                            ensure_ascii=False,
                            sort_keys=True,
                            allow_nan=False,
                            separators=(",", ":"),
                        )
                        + "\n"
                    )
                    count += 1
                out.flush()
            print(page["id"], len(trials), "fields collected", flush=True)
    if set(a) != timing.keys() or set(b) != timing.keys():
        raise ValueError("Unmatched captures")
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    runtime = dict(
        inkproof=__version__,
        platform=platform.system(),
        arch=platform.machine(),
        python=platform.python_version(),
        pillow=PIL.__version__,
        numpy=np.__version__,
        opencv=cv2.__version__,
        max_rss_mib=round(used / (1048576 if sys.platform == "darwin" else 1024), 2),
        timing=timing,
        rows=count,
        full_render=complete,
        natural=natural,
        catalog_sha256=hashlib.sha256(catalog.read_bytes()).hexdigest(),
        field_sha256=hashlib.sha256((directory / "fields.jsonl").read_bytes()).hexdigest(),
    )
    (directory / "runtime.json").write_text(json.dumps(runtime, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("catalog", "ppocr", "tesseract", "directory"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--controlled-only", action="store_true")
    parser.add_argument("--skip-global-render", action="store_true")
    args = parser.parse_args()
    run(
        args.catalog,
        args.ppocr,
        args.tesseract,
        args.directory,
        natural=not args.controlled_only,
        complete=not args.skip_global_render,
    )
