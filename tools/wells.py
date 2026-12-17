"""Build the two well-table demonstrations from the published benchmark.

The CLI and SDK read only the resulting example inputs. The preparation
step writes tiny images without labels for two separate OCR adapters.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof import audit, sufficient_window

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "benchmarks"
CORPUS = BASE / "engineering"
STUDY = BASE / "results/engineering"
CAPTURES = BASE / "results/captures/engineering"
PACKAGE = ROOT / "src/inkproof/demo"
EXAMPLES = ROOT / "examples/wells"
READERS = {"ppocr": "PP-OCRv6", "tesseract": "Tesseract"}
TRACKS = {"wsp887-120": "ppocr", "wsp887-144": "controlled"}
TARGET, MISSED = "wsp887-120-r11c03", "wsp887-144-r14c04"
MARK = [1529, 1049, 1534, 1055]
LEVELS = (100, 80, 60, 40, 20, 0)


def lines(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def dump(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cut(pixels, box):
    x, y, r, b = box
    return pixels[y:b, x:r]


def inputs():
    pages = {p["id"]: p for p in lines(CORPUS / "pages.jsonl")}
    raw = {r["id"]: r for r in lines(STUDY / "fields.jsonl")}
    images, metadata, claims = [], [], []
    for i, (page, track) in enumerate(TRACKS.items(), 1):
        p = pages[page]
        src = CORPUS / p["image"]
        if sha(src.read_bytes()) != p["sha256"]:
            raise ValueError("Changed scan")
        with Image.open(src) as im:
            image = np.array(im.convert("L"))
        images.append(image)
        metadata.append(
            dict(
                page=i,
                original=page,
                track=track,
                png_sha256=p["sha256"],
                gray=sha(image.tobytes()),
            )
        )
        words = []
        for w in p["words"]:
            d = raw[w["id"]]
            if d["box"] != w["box"] or d["page"] != page or d["truth"] != w["text"]:
                raise ValueError("Mismatched annotation")
            words.append(
                dict(
                    id=w["id"],
                    box=w["box"],
                    text=d["claims"][track],
                    label=f"Row {w['row']} · C{w['column']}",
                )
            )
        claims.append(dict(page=i, size=list(image.shape[::-1]), words=words))
    return images, {"pages": claims}, metadata, raw


def variations(gray, box):
    # All changes are to the small leading component. The original source stays untouched.
    original = cut(gray, MARK)
    if not set(np.unique(original)) == {0, 255}:
        raise ValueError("Expected binary source patch")
    for level in LEVELS:
        array = gray.copy()
        patch = cut(array, MARK)
        patch[original == 0] = round(255 * (100 - level) / 100)
        yield level, array, cut(array, box)


def prepare(folder):
    images, _, _, raw = inputs()
    folder.mkdir(parents=True, exist_ok=False)
    records = []
    for i, (_, _, patch) in enumerate(variations(images[0], raw[TARGET]["box"])):
        file = folder / f"crop-{i}.png"
        Image.fromarray(patch).save(file)
        record = dict(
            id=f"site-{i}",
            image=file.name,
            sha256=sha(file.read_bytes()),
            words=[dict(id="field", box=[0, 0, *patch.shape[::-1]])],
        )
        records.append(json.dumps(record))
    (folder / "coordinates.jsonl").write_text("\n".join(records) + "\n")


def readings(raw):
    result = []
    for key, name in READERS.items():
        predictions = {}
        path = CAPTURES / (key + ".jsonl")
        reader = [p for p in lines(path) if p["id"] in TRACKS]
        for page in reader:
            for word in page["words"]:
                f = word["id"]
                prediction = {"text": word["text"], "score": word["confidence"]}
                if prediction != {
                    "text": raw[f]["claims"][key],
                    "score": raw[f]["confidence"][key],
                }:
                    raise ValueError("OCR and benchmark differ")
                predictions[f] = prediction
        result.append(
            dict(
                name=name,
                version=reader[0]["version"],
                capture_sha256=sha(path.read_bytes()),
                predictions=predictions,
            )
        )
    return result


def borders(image, claims, box):
    x, y, r, b = box
    outcomes = []
    for pad in (1, 2, 4):
        extended = [x - pad, y - pad, r + pad, b + pad]
        delta = cut(image, extended)
        if np.count_nonzero(delta < 255) != np.count_nonzero(cut(image, box) < 255):
            raise ValueError("The new margin must contain only white pixels")
        words = [dict(w, box=extended) if w["id"] == TARGET else w for w in claims]
        result = audit(image, words, detail=False, embed=False, check_edges=False, coverage=False)
        found = next(f for f in result.findings if f["ids"] == [TARGET])
        outcomes.append(
            {
                "margin": pad,
                "added_white": delta.size - cut(image, box).size,
                "box": extended,
                "status": found["status"],
                "proposal": found["evidence"].get("proposal"),
                "suggestion": found["suggestion"],
                "warnings": found["evidence"]["warnings"],
            }
        )
    return outcomes


def replay_variations(folder, gray, data, raw):
    records = lines(folder / "coordinates.jsonl")
    predictions = {k: lines(folder / (k + ".jsonl")) for k in READERS}
    if {len(records), *(len(v) for v in predictions.values())} != {len(LEVELS)}:
        raise ValueError("One capture per contrast and reader required")
    box = raw[TARGET]["box"]
    runs = []
    for i, (level, image, patch) in enumerate(variations(gray, box)):
        file = folder / f"crop-{i}.png"
        with Image.open(file) as saved:
            if not np.array_equal(patch, np.asarray(saved)):
                raise ValueError("Incorrect OCR contrast input")
        results = {}
        for reader, measurements in predictions.items():
            obs = measurements[i]
            if (
                obs["id"] != records[i]["id"]
                or obs["sha256"] != sha(file.read_bytes())
                or obs["engine"] != reader
                or len(obs["words"]) != 1
            ):
                raise ValueError("Mismatched input")
            word = obs["words"][0]
            results[reader] = dict(text=word["text"], score=word["confidence"])
            if i == 0 and (
                word["text"] != raw[TARGET]["claims"][reader]
                or word["confidence"] != raw[TARGET]["confidence"][reader]
            ):
                raise ValueError("Full contrast must match the released OCR observations")
        report = audit(
            image,
            data["pages"][0]["words"],
            detail=False,
            embed=False,
            check_edges=False,
            coverage=False,
        )
        site = next(f for f in report.findings if f["ids"] == [TARGET])
        record = dict(
            contrast=level,
            gray_sha256=sha(image.tobytes()),
            crop_sha256=sha(patch.tobytes()),
            changed=int(np.count_nonzero(cut(gray, box) != patch)),
            readers=results,
            borders=borders(image, data["pages"][0]["words"], box),
            status=site["status"],
            proposal=site["evidence"].get("proposal"),
            suggestion=site["suggestion"],
        )
        print(record, flush=True)
        runs.append(record)
    return {"mark": MARK, "runs": runs}


def package(folder):
    from inkproof.opening import opening_certificate
    from inkproof.wells import wells_demo

    images, data, metadata, raw = inputs()
    EXAMPLES.mkdir(exist_ok=True, parents=True)
    sequence = [Image.fromarray(a) for a in images]
    path = PACKAGE / "wells.tif"
    sequence[0].save(
        path, save_all=True, append_images=sequence[1:], compression="tiff_adobe_deflate"
    )
    bundle = dict(
        members=metadata,
        sha256=sha(path.read_bytes()),
        claims=data,
        target=TARGET,
        missed=MISSED,
        references={k: raw[k]["truth"] for k in (TARGET, MISSED)},
        engines=readings(raw),
        experiment=replay_variations(folder, images[0], data, raw),
    )
    dump(PACKAGE / "wells.json", bundle)
    dump(EXAMPLES / "claims.json", data)
    report = wells_demo(validate=True)
    for f in report.findings:
        key = f["ids"][0]
        r = raw[key]
        expected = r["results"][TRACKS[r["page"]]]["table"]
        for k in ("status", "suggestion", "kind"):
            if f[k] != expected[k]:
                raise ValueError(f"Changed {k} at {key}")
        if key in (TARGET, MISSED):
            stem = "caught" if key == TARGET else "missed"
            pair = f["evidence"]["comparison"]
            dump(EXAMPLES / (stem + "-witness.json"), pair["witness"])
            dump(EXAMPLES / (stem + "-window.json"), sufficient_window(pair)["certificate"])
    disputed = next(f for f in report.findings if f["ids"] == [MISSED])
    pair = disputed["evidence"]["comparison"]
    dump(EXAMPLES / "comparison.json", pair)
    opening = opening_certificate(pair, page=images[1])
    if opening["k"] != 6 or opening["shared"]["k"] != 3:
        raise ValueError("The opening diagnostic did not reproduce")
    report["example"]["opening"] = opening
    dump(PACKAGE / "opening.json", opening)
    report.save(folder / "wells.json")
    report.save(ROOT / "docs/wells.html")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step", choices=["prepare", "package"])
    ap.add_argument("directory", type=Path)
    args = ap.parse_args()
    (prepare if args.step == "prepare" else package)(args.directory)
