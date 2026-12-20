"""Bind four blind shards to their pixels and write the priority ledger.

No reference key enters this step. Run on completed downloads before
loading references. Repeating a run checks the previous bytes.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from hashlib import sha256
from pathlib import Path

from PIL import Image

from inkproof.aperture import aperture_test
from inkproof.conditional import MODEL_SHA256
from inkproof.context import VIEWS, context_priority

from .predict import PANELS, ROOT, encode, require, roster, sha

RESULTS = ROOT / "benchmarks/results/aperture"


def read(file):
    return list(map(json.loads, file.read_bytes().splitlines()))


def keep(path, raw):
    if path.exists():
        require(path.read_bytes() == raw, "Existing output differs " + path.name)
    else:
        with path.open("xb") as f:
            f.write(raw)


def captures(panel, folder, jobs):
    tables = {}
    for engine, parts in (("pp", 2), ("vision", 1), ("tesseract", 1)):
        complete = [None] * len(jobs)
        for i in range(parts):
            path = folder / f"{panel}-{engine}-{i}"
            raw = path / "predictions.jsonl"
            meta = json.loads((path / "runtime.json").read_bytes())
            require(
                meta["panel"] == panel
                and meta["engine"] == engine
                and meta["part"] == i
                and meta["parts"] == parts
                and meta["ledger_sha256"] == sha(raw)
                and meta["input_sha256"] == PANELS[panel][1],
                "Wrong model ledger",
            )
            if engine == "pp":
                require(
                    meta["settings"]["model_sha256"] == MODEL_SHA256
                    and "integer bilinear v1" in meta["settings"]["preprocess"],
                    "Changed model",
                )
            shard = read(raw)
            require(len(shard) == meta["count"] == len(jobs[i::parts]), "Missing outputs")
            complete[i::parts] = shard
        for row, (key, _, inner, pin) in zip(complete, jobs, strict=True):
            require(
                row["id"] == key and row["inner"] == inner and row["image_sha256"] == pin,
                "Changed order or input",
            )
        tables[engine] = complete
    return tables


def controls(buf, w, inner, geometry):
    a, _, b, h = inner
    threshold = geometry["levels"]
    missing = {"offset": 0.0, "contact": 0.0, "seam": 0.0, "trim": 0.0}
    if threshold is None:
        return missing
    cols = [sum(v <= threshold[0] for v in buf[x::w]) for x in range(a, b)]
    loc = [x for x, c in enumerate(cols) if c]
    if not loc:
        return missing
    bridges = [
        sum(
            m <= threshold[0] and n <= threshold[0]
            for m, n in zip(buf[x - 1 :: w], buf[x::w], strict=True)
        )
        for x in [a, b]
        if 0 < x < w
    ]
    return dict(
        offset=abs(sum(loc) / len(loc) - (b - a - 1) / 2) / (b - a),
        contact=max(cols[0], cols[-1]) / h,
        seam=max(bridges, default=0) / h,
        trim=-min(loc[0], b - a - 1 - loc[-1]) / h,
    )


def signals(row, v, t, gray, w):
    inner = row["inner"]
    geometry = aperture_test(gray, inner, width=w)
    require(row["geometry"] == geometry, "Changed geometry")
    views = row["views"]
    require(set(views) == set(VIEWS), "Missing intervention")
    reads = {k: views[k]["greedy"]["text"].strip() for k in VIEWS}
    reads.update(vision=v["text"].strip(), tesseract=t["text"].strip())
    raw = views["original"]["greedy"]
    conf = raw["confidence"]
    text = reads["original"]
    scores = {k: views[k]["support"] for k in VIEWS}
    pri = context_priority(row)
    g = (geometry["distance"] or 0) / inner[3]
    flags = geometry["status"] == "inspect"
    vscore = v["confidence"]
    tscore = t["confidence"]
    cue = dict(
        mean=1 - conf,
        weakest=1 - min(raw["glyph_scores"], default=0),
        vision_disagreement=int(reads["vision"] != text),
        tess_disagreement=int(reads["tesseract"] != text),
        all_disagreement=int(not (text == reads["vision"] == reads["tesseract"])),
        vision_conflict=(vscore or 0) if reads["vision"] != text else 0,
        tess_conflict=(tscore or 0) if reads["tesseract"] != text else 0,
        numeric=int(re.fullmatch(r"(?=(?:\D*\d){2,6}\D*$)[0-9]+(?:[.,·][0-9]+)?", text) is None),
        votes=sum(text != reads[k] for k in VIEWS) / 4,
        change=int(reads["wide"] != text),
        padding=int(reads["paper"] != text),
        boundary=g,
        warning=int(flags),
        combined=max(10 * g, 20 * (1 - conf)),
        extension=int(pri["extension"] is not None),
        repeat=int(pri["corroborated_extension"]),
        **controls(gray, w, inner, geometry),
    )
    for label in ("literal", "window", "substring"):
        mass = [(scores[k] or {}).get(label if k != "original" else "literal", 0.0) for k in VIEWS]
        cue[label + "_worst"] = 1 - min(mass)
        cue[label + "_best"] = 1 - max(mass)
        cue[label + "_mean"] = 1 - sum(mass) / len(mass)
        cue[label + "_wide"] = 1 - mass[-1]
        cue[label + "_paper"] = 1 - max(mass[:2])
        cue[label + "_two"] = 1 - max(mass[0], mass[-1])
        cue[label + "_one_side"] = 1 - max(mass[:4])
    cue["literal"] = 1 - (scores["original"] or {}).get("literal", 0.0)
    cue["priority"] = pri["priority"] if pri["priority"] is not None else 1.0
    require(
        abs(cue["substring_best"] - (pri["doubt"] if pri["doubt"] is not None else 1)) < 1e-12,
        "Changed priority",
    )
    for name in VIEWS:
        s = scores[name]
        if name != "original" and s is not None:
            require(
                0 <= s["literal"] <= s["window"] + 1e-9
                and s["window"] <= s["substring"] + 1e-9
                and s["substring"] <= 1,
                "Event masses not nested",
            )
    require(all(math.isfinite(u) for u in cue.values()), "Nonfinite score")
    return dict(
        id=row["id"],
        original_sha256=row["original_sha256"],
        reads=reads,
        scores=cue,
        pp=conf,
        vision=vscore,
        tesseract=tscore,
        side=pri["extension"],
        edge_status=geometry["status"],
        unsupported=not text or scores["original"] is None,
    )


def bind(panel, folder):
    jobs = roster(panel)
    data = captures(panel, folder, jobs)
    output = []
    for i, (_, file, box, _) in enumerate(jobs):
        row, v, t = (data[name][i] for name in ["pp", "vision", "tesseract"])
        with Image.open(file) as im:
            gray = im.tobytes()
            original = sha256(im.crop(box).tobytes()).hexdigest()
            require(all(r["original_sha256"] == original for r in (row, v, t)), "Different centers")
            w = im.width
            x, _, r, h = box
            for key in VIEWS:
                treatment = im.copy()
                if key == "original":
                    treatment = im.crop(box)
                else:
                    if key in ("paper", "right"):
                        treatment.paste(255, (0, 0, x, h))
                    if key in ("paper", "left"):
                        treatment.paste(255, (r, 0, w, h))
                actual = row["views"][key]
                require(
                    actual["sha256"] == sha256(treatment.tobytes()).hexdigest()
                    and actual["size"] == list(treatment.size),
                    "Wrong exposure",
                )
        output.append(signals(row, v, t, gray, w))
    return output


def manifest(folder):
    files = sorted(p for p in (folder / "captures").glob("*/*") if p.is_file())
    expected = (
        8
        if folder.name == "development"
        or any(p.parent.name.startswith("development-") for p in files)
        else 12
    )
    require(len(files) == expected, "Expected four full jobs and their runtime metadata")
    files.append(folder / "priorities.jsonl")
    return "".join(sha(p) + "  " + p.relative_to(folder).as_posix() + "\n" for p in files).encode()


def write(panel, folder):
    cases = bind(panel, folder / "captures")
    raw = "".join(encode(v) + "\n" for v in cases).encode()
    keep(folder / "priorities.jsonl", raw)
    keep(folder / "CAPTURES.sha256", manifest(folder))
    print(panel, len(cases), sha(folder / "CAPTURES.sha256"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=list(PANELS))
    p.add_argument("--folder", type=Path)
    args = p.parse_args()
    write(args.panel, args.folder or RESULTS / args.panel)
