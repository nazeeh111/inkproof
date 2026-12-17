"""Check the ID replay and compare error rankings on the same CORD Tesseract claims."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import pickletools
import random
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image
from scipy.stats import rankdata

from benchmarks.receipts import prepare
from benchmarks.study.metrics import ranking, resample
from inkproof import engine

ROOT = prepare.ROOT.parents[1]
CORD = "2a14813caddeaf972b5c5d1d99c54b2b5787fef1"
SPLITS = (
    # directory, member prefix, receipts, words, SHA-256 over concatenated CORD JSONs
    (
        "train",
        "train",
        800,
        19367,
        "d61376ffca199420d53455ee2d14048126aa03e359206a72064a96a67cfeafd3",
    ),
    (
        "validation",
        "val",
        100,
        2186,
        "5ba8539f10d48fd6fd2df36ed7e90fbaebaef76e54fc5c682c403c8ef084c48e",
    ),
    ("test", "test", 100, 2356, "a1cdab96d99db2edd99836c89efc59549953352467de0b9625618ed823a432d6"),
)
LOCUS = {
    "splits.jsonl": "e296daeaf34d9412d316c4be6044fc6a3e59baaffc487323c6e244e58f0c028b",
    "hyp_tess.jsonl": "4cc78fc2fc5e90dc7110a5c1dde4d056b15d8798c4f3f34c8998a68db373f40b",
    "reocr_CORD.json": "dba669ba96114635cf2c33f4c63e411993c9b559183fe1caf0cf83f493405672",
    "preds_CORD.npy": "7002667b045c7bae8f5a18313a37113e20414723e0ac83bc7c2c49a3bdfebad4",
}
TEST = [f"CORD_test_{i:05}" for i in range(2356)]
KEY = "LOCUS-GNN (pretrained, fine-tuned)|25"
PLAN = "9cd444dbf3aa2c5cfc628fea661adabb0095ecaf1e348356c90ee82ec16e186e"
SENSITIVITY = "b80b8d7a556b9d4ce9651e5a8057c8122232b75982beac884700d5d651e2fa5e"
JOIN = "12b8c606d3f3daab4edc4e4bc07c195f2628f44f18f29b57a96cf841ab3a03c5"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def pinned(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"Input changed: {path.name}")
    return data


def receipts():
    require(
        Path(engine.__file__).resolve() == ROOT / "src/inkproof/engine.py", "Use PYTHONPATH=src"
    )
    pinned(Path(__file__).with_name("PLAN.md"), PLAN)
    pinned(Path(__file__).with_name("SENSITIVITY.md"), SENSITIVITY)
    pinned(
        prepare.ROOT / "prepare.py",
        "23a71f1b60c3d5d2da38eafdd57454a51d47046d66ac13f8c3242038593b4c31",
    )
    frozen = pinned(
        ROOT / "benchmarks/freeze.json",
        "c4bfd288bea8baccf9208a59187c04e406733b04982a2b7386640f7a45c54430",
    )
    for name, digest in json.loads(frozen)["files"].items():
        if name.startswith(("src/inkproof/", "benchmarks/receipts/", "benchmarks/study/metrics")):
            pinned(ROOT / name, digest)
    return list(map(json.loads, (prepare.ROOT / "pages.jsonl").read_bytes().splitlines()))


def annotations(archive, split, prefix, count, n, expected):
    """Keep source positions in publisher order. All rows must pass the crop filter."""
    h = hashlib.sha256()
    rows = {}
    for i in range(count):
        filename = f"{split}/json/{prefix}_{i:06}.json"
        member = archive.getinfo(f"Uncertainty-Aware-Document-AI-{CORD}/data/CORD/{filename}")
        require(member.file_size < 65536, "Oversize annotation")
        data = archive.read(member)
        h.update(data)
        gt = json.loads(data)["ground_truth"]
        if isinstance(gt, str):
            gt = json.loads(gt)
        meta = gt["meta"]
        require(meta["image_id"] == i and meta["version"] == "2.0.0", "Wrong image order")
        dims = [meta["image_size"][d] for d in ("width", "height")]
        for line, group in enumerate(gt["valid_line"]):
            for j, word in enumerate(group["words"]):
                # Every row must survive LOCUS's nonempty and padded-size checks.
                q = word["quad"]
                sides = []
                for axis, limit in zip("xy", dims, strict=True):
                    v = [q[f"{axis}{k}"] for k in range(1, 5)]
                    sides.append(min(limit, max(v) + 2) - max(0, min(v) - 2))
                require(sides[0] >= 6 and sides[1] >= 8 and word["text"].strip(), "Ineligible row")
                shape = (*dims, *(q[f"{d}{k}"] for k in range(1, 5) for d in "xy"))
                rows[i, f"l{line:03}w{j:02}"] = (shape, word if split == "test" else None)
    require(len(rows) == n and h.hexdigest() == expected, f"Wrong CORD annotations: {split}")
    return rows


def geometry_overlap(pool, test, selected):
    """Post hoc receipt exclusions using source dimensions and original corners only."""
    shapes = {shape for shape, _ in pool}
    matches = [
        (f"cord-test-{i:03}", name) for (i, name), (shape, _) in test.items() if shape in shapes
    ]
    excluded = {receipt for receipt, _ in matches}
    return excluded, {
        "pool_size": len(pool),
        "matching_words": len(matches),
        "matching_selected_words": sum(k in selected for k in matches),
        "excluded_receipts": len(excluded),
    }


def replay(archive, pages):
    with ZipFile(archive) as z:
        train, valid, test = [annotations(z, *spec) for spec in SPLITS]
    # The training cap of 8,000 applies only *after* shuffling both training splits.
    rng = random.Random(0)
    pool = [*train.values(), *valid.values()]
    rng.shuffle(pool)
    keys = list(test)
    rng.shuffle(keys)
    mapped = {(f"cord-test-{i:03}", field): key for (i, field), key in zip(keys, TEST, strict=True)}
    selected = {(p["id"], w["id"]): w for p in pages for w in p["words"]}
    triples = [(*k, v) for k, v in mapped.items() if k in selected]
    packed = json.dumps(triples, separators=(",", ":")).encode()
    require(len(triples) == len(selected) == 924, "Incomplete match")
    require(hashlib.sha256(packed).hexdigest() == JOIN, "ID replay changed")
    for (i, name), (_, annotation) in test.items():
        field = selected.get((f"cord-test-{i:03}", name))
        if field is not None:
            require(field["quad"] == annotation["quad"], "Corners disagree")
            require(field["text"] == annotation["text"], "Reference versions disagree")
    overlaps = {
        "capped": geometry_overlap(pool[:8000], test, selected),
        "uncapped": geometry_overlap(pool, test, selected),
    }
    return mapped, [test[k][1]["text"] for k in keys], overlaps


def predictions(path):
    """Read two numeric payloads from this exact NPY file without executing a pickle."""
    stream = io.BytesIO(pinned(path, LOCUS[path.name]))
    require(np.lib.format.read_magic(stream) == (1, 0), "Unexpected NPY version")
    shape, _, dtype = np.lib.format.read_array_header_1_0(stream)
    require(shape == () and dtype.hasobject, "Unexpected NPY format")
    ids, blocks, active = [], {}, None
    for op, value, _ in pickletools.genops(stream):
        if isinstance(value, str) and value.startswith("CORD_test_"):
            ids.append(value)
        elif value in ("y", KEY):
            active = value
        elif active and op.name == "BINBYTES":
            blocks[active] = value
            active = None
    require(ids == TEST, "Unexpected prediction IDs")
    correct = np.frombuffer(blocks["y"], dtype="<i8")
    probabilities = np.frombuffer(blocks[KEY], dtype="<f4").reshape(5, len(TEST))
    require(np.all((0 <= probabilities) & (probabilities <= 1)), "Invalid ensemble outputs")
    return correct, -probabilities.mean(axis=0)


def normalize(text):
    return " ".join(text.split())


def released(directory, references):
    rows = {}
    for name in ("splits.jsonl", "hyp_tess.jsonl"):
        data = pinned(directory / name, LOCUS[name])
        rows[name] = list(map(json.loads, data.splitlines()))
    ids = [r["id"] for r in rows["splits.jsonl"] if r["split"] == "test"]
    require(ids == TEST, "Wrong published split")
    test = [r for r in rows["hyp_tess.jsonl"] if r["id"].startswith("CORD_test_")]
    require([r["id"] for r in test] == ids, "Unexpected claim order or duplicates")
    claims = {r["id"]: r for r in test}
    pq = json.loads(pinned(directory / "reocr_CORD.json", LOCUS["reocr_CORD.json"]))
    require(claims.keys() == pq.keys() == set(ids), "Missing claims or PARSeq scores")
    correct, scores = predictions(directory / "preds_CORD.npy")
    result = {}
    for key, truth, bit, score in zip(ids, references, correct, scores, strict=True):
        text = claims[key]["hyp"]
        agree = normalize(text) == normalize(pq[key]["parseq"])
        require(bit == int(normalize(text) == normalize(truth)), "Test label mismatch")
        result[key] = {
            "claim": text,
            "correct": bool(bit),
            "scores": {
                "locus": float(score),
                "parseq": (-1 if agree else 1) * pq[key]["parseq_conf"],
                "tesseract": -claims[key]["conf"],
                "syntax": int(not prepare.LITERAL.fullmatch(text)),
            },
        }
    return result


def visual(image, fields):
    with Image.open(image) as im:
        gray = np.asarray(im)
    report = engine.verify(
        gray, fields, check_edges=False, coverage=False, embed=False, detail=False
    )
    scores = {
        f["ids"][0]: (f["status"], f["evidence"].get("review_score", 0.0)) for f in report.findings
    }
    require(len(scores) == len(fields) == len(report.findings), "Lost a finding")
    return scores


def compare(directory):
    cv2.setNumThreads(1)
    pages = receipts()
    mapped, references, overlaps = replay(directory / "annotations.zip", pages)
    saved = released(directory, references)
    for page in pages:
        for w in page["words"]:
            observed = saved[mapped[page["id"], w["id"]]]
            require((w["text"] == observed["claim"]) == observed["correct"], "Literal mismatch")
    rows = []
    for page in pages:
        observations = {w["id"]: saved[mapped[page["id"], w["id"]]] for w in page["words"]}
        fields = [
            {"id": w["id"], "box": w["box"], "text": observations[w["id"]]["claim"]}
            for w in page["words"]
        ]
        scores = visual(prepare.ROOT / page["image"], fields)
        for w in page["words"]:
            observation = observations[w["id"]]
            status, score = scores[w["id"]]
            rows.append(
                {
                    "family": page["id"],  # bootstrap cluster
                    "resized": page["resized"],
                    "truth": w["text"],
                    "claim": observation["claim"],
                    "scores": {**observation["scores"], "inkproof": score},
                    "status": status,
                }
            )
    all_errors = np.array([not s["correct"] for s in saved.values()])
    checks = {
        "ordered_triples_sha256": JOIN,
        "label_checks": len(saved),
        "literal_checks": len(rows),
        "source_errors": int(all_errors.sum()),
        "source_auroc": {
            method: auroc(all_errors, [r["scores"][method] for r in saved.values()])
            for method in ("locus", "parseq", "tesseract")
        },
    }
    return rows, checks, overlaps


def auroc(errors, values):
    n, e = len(errors), int(errors.sum())
    u = rankdata(values)[errors].sum() - e * (e + 1) / 2
    return float(u / (e * (n - e))) if 0 < e < n else None


def summarize(rows):
    errors = np.array([r["truth"] != r["claim"] for r in rows])
    n, e = len(rows), int(errors.sum())
    result = {}
    for method in rows[0]["scores"]:
        values = [r["scores"][method] for r in rows]
        metrics = ranking(errors, values)
        metrics.pop("prevalence")
        metrics["auroc"] = auroc(errors, values)
        result[method] = metrics
    return {
        "receipts": len({r["family"] for r in rows}),
        "words": n,
        "errors": e,
        "prevalence": e / n,
        "blank_claims": sum(not r["claim"].strip() for r in rows),
        "rankings": result,
    }


def report(rows, replay_checks, overlaps):
    boot = resample(rows, ["inkproof", "locus"], seed=19387, draws=4000)
    all_rows = summarize(rows)
    ranking_all = all_rows["rankings"]
    return {
        "alignment": replay_checks,
        "inkproof_abstentions": {
            "words": sum(r["status"] == "abstain" for r in rows),
            "errors": sum(r["status"] == "abstain" and r["truth"] != r["claim"] for r in rows),
        },
        "post_hoc_geometry": {
            name: {
                **metadata,
                "remaining": summarize([r for r in rows if r["family"] not in excluded]),
            }
            for name, (excluded, metadata) in overlaps.items()
        },
        "all": all_rows,
        "numeric_claim": summarize([r for r in rows if not r["scores"]["syntax"]]),
        "original_size": summarize([r for r in rows if not r["resized"]]),
        "resized": summarize([r for r in rows if r["resized"]]),
        "inkproof_minus_locus_ap": {
            "difference": ranking_all["inkproof"]["ap"] - ranking_all["locus"]["ap"],
            "paired_receipt_bootstrap_95": boot["paired_gain"]["locus"],
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Five pinned inputs listed in README.md")
    print(
        json.dumps(
            report(*compare(parser.parse_args().directory)),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
