"""Apply one registered five-digit challenge to held-out pages."""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof.ranking import _fit_fields, _rank_field
from inkproof.samples import repetition

from ..boundary.collect import BASE, READERS, _lookup, captured, measure
from ..boundary.generate import clip, digest, write
from ..trials import read_corpus

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FROZEN = "5e42370a82a6493ce7512987d4ddeb30e053f17fe499a12fe921a3470a5a6ef0"
TRACKS = ("bare", "marked", *READERS)


def check():
    pins = json.loads((HERE / "lock.json").read_bytes())
    for filename, h in pins.items():
        if digest(ROOT / filename) != h:
            raise ValueError("Changed input " + filename)


def parse(s):
    if re.fullmatch(r"[0-9]{5}", s):
        return -1
    if re.fullmatch(r"[0-9]*\.[0-9]+", s) and len(s) == 6:
        return s.index(".")
    return None


def render(digits, position):
    if position is None:
        return None
    if position == -1:
        return digits
    return digits[:position] + "." + digits[position:]


def component(patch):
    """Locate separated low dots without a font, reading model or reference."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(
        (patch < 128).astype(np.uint8), connectivity=8
    )
    if n < 6 or n > 200:
        return None
    size = stats[1:, 3]
    height = float(np.median(np.partition(size, -5)[-5:]))
    if height < 7:
        return None
    tall = [
        tuple(map(int, row))
        for row in stats[1:]
        if 0.62 * height <= row[3] <= 1.45 * height
        and row[4] >= 0.045 * height**2
        and row[2] < 1.1 * height
    ]
    if len(tall) != 5:
        return None
    baseline = np.median([y + h for x, y, w, h, s in tall])
    dots = []
    for x, y, w, h, s in stats[1:]:
        if (
            s >= max(2, 0.003 * height**2)
            and max(w, h) <= 0.38 * height
            and 0.42 <= w / h <= 1.9
            and abs(y + h - baseline) <= 0.20 * height
            and all(x + w <= a or x >= a + b for a, _, b, _, _ in tall)
        ):
            dots.append(sum(a < x for a, _, _, _, _ in tall))
    return -1 if not dots else dots[0] if len(dots) == 1 and dots[0] < 5 else None


def rank_sheet(gray, fields, digits, repeat, adapt):
    bank = _fit_fields(gray, fields, adapt=adapt)
    outcomes = {}
    for key, box in fields.items():
        values = [render(digits[key], i) for i in range(-1, 5)]
        r = _rank_field(bank[key], clip(gray, box), values, repeat, detail=False)
        nominal = r["ranking"][0]["text"] if r.get("nominal_margin", 0) > 0 else None
        outcomes[key] = dict(
            decision=r["decision"],
            nominal=nominal,
            blocked=r["blocked"],
            minimum=r.get("minimum_changes"),
            margin=r.get("nominal_margin"),
            losses={v["text"]: v["loss"] for v in r["ranking"]},
            rivals=r["comparisons"],
        )
    return outcomes


def job(page, gray, pp, te):
    rows = {}
    omitted = []
    for i, w in enumerate(page["words"]):
        q = w["id"]
        if parse(w["text"]) is None:
            omitted.append({"id": q, "page": page["id"], "reason": "grammar"})
            continue
        d = w["text"].replace(".", "")
        pos = 1 + sha256((page["id"] + "/" + q).encode()).digest()[0] % 4
        reads = dict(ppocr=pp[q]["text"], tesseract=te[q]["text"])
        marked = render(d, pos) if "." not in w["text"] else w["text"]
        # Geometry is provided separately. Opaque keys hide row or column metadata.
        rows[str(i)] = dict(
            id=q,
            page=page["id"],
            box=w["box"],
            truth=w["text"],
            claims={"bare": d, "marked": marked, **reads},
            confidence=dict(ppocr=pp[q]["confidence"], tesseract=te[q]["confidence"]),
            methods={},
            locations={},
        )
    if not rows:
        return [], [], omitted
    boxes = {k: r["box"] for k, r in rows.items()}
    digits = {k: r["claims"]["bare"] for k, r in rows.items()}
    times = []
    for method in ("component", "rank", "unadapted"):
        tick, cpu = perf_counter(), process_time()
        if method == "component":
            for k, r in rows.items():
                patch = clip(gray, r["box"])
                loc = r["locations"]
                loc[method] = render(digits[k], component(patch))
                for e in READERS:
                    loc[e] = render(digits[k], parse(r["claims"][e]))
                loc["consensus"] = loc["ppocr"] if loc["ppocr"] == loc["tesseract"] else None
                loc["never"] = digits[k]
        else:
            repeat = repetition(gray)
            out = rank_sheet(gray, boxes, digits, repeat, method == "rank")
            for k, r in rows.items():
                r[method] = out[k]
                r["locations"][method] = out[k]["decision"]
                r["locations"][method + "_nominal"] = out[k]["nominal"]
        times.append(
            dict(
                method=method,
                fields=len(rows),
                page=page["id"],
                elapsed=perf_counter() - tick,
                cpu=process_time() - cpu,
                track="positions",
            )
        )
    for track in TRACKS:
        claims = [dict(id=k, box=w["box"], text=w["claims"][track]) for k, w in rows.items()]
        for name in BASE:
            status, timing = measure(gray, claims, name)
            for k, r in rows.items():
                r["methods"].setdefault(track, {})[name] = status[k]
            times.append(dict(page=page["id"], track=track, method=name, **timing))
    return list(rows.values()), times, omitted


def collect(catalog, captures, out):
    check()
    if digest(catalog) != FROZEN:
        raise ValueError("Not the registered decimal source")
    cv2.setNumThreads(1)
    pages = list(read_corpus(catalog))
    engines = {e: captured(captures / (e + ".jsonl"), e) for e in READERS}
    if any(doc.keys() != {p["id"] for p in pages} for doc in engines.values()):
        raise ValueError("Wrong reader bindings")
    out.mkdir(exist_ok=True, parents=True)
    if (out / "fields.jsonl").exists():
        raise FileExistsError("Choose fresh output")
    pins = dict(
        catalog=digest(catalog),
        lock=digest(HERE / "lock.json"),
        **{e: digest(captures / (e + ".jsonl")) for e in READERS},
    )
    jobs = out / ".pages"
    jobs.mkdir(exist_ok=True)
    records, times, omitted = [], [], []
    for i, p in enumerate(pages):
        f = jobs / (str(i) + ".json")
        if f.exists():
            data = json.loads(f.read_bytes())
            if data["inputs"] != pins:
                raise ValueError("Checkpoint differs")
        else:
            gray = np.asarray(Image.open(catalog.parent / p["image"]).convert("L"))
            answers = [_lookup(engines[e], p) for e in READERS]
            a, b, c = job(p, gray, *answers)
            data = dict(inputs=pins, records=a, times=b, omitted=c)
            write(f, [data])
        records.extend(data["records"])
        times.extend(data["times"])
        omitted.extend(data["omitted"])
        print(p["id"], len(data["records"]), "completed", flush=True)
    write(out / "fields.jsonl", records)
    write(out / "runtime.jsonl", times)
    write(out / "inputs.json", [dict(pins=pins, excluded=omitted)])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "captures", "out"):
        ap.add_argument(name, type=Path)
    collect(**vars(ap.parse_args()))
