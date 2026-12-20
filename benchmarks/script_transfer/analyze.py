"""Evaluate the frozen two-track script-placement transfer study without fitting or predicting."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

TRACKS = ("blind", "native")
MINIMUM = {"matched": 12, "challenge": 8}
POSITIONS = ("super", "sub", "baseline")
SIMPLE = ("box", "centroid", "bottom", "midpoint")
METHODS = (
    "trim",
    "raw",
    "trim_nominal",
    "percent",
    "trim4",
    "raw4",
    "layout",
    "order",
    "nominal",
    "thresholds",
    "edits",
    *SIMPLE,
)
SEED = 854
DRAWS = 4000

# Decisions, timing and environment were published together, before the answer join.
COMMIT = "f42b9253a9aad205d71147f22849d496163a37ff"
LOCK = "3cbafe1030e02fdffe02397633ddc227cbc151aee84835ccde4009dc3fca6042"
PREDICTIONS = {
    "blind.jsonl": "29d9758bb8d0cdfe3352981d8c8c688eb16c8d479f25025eac8c041a9e18043e",
    "native.jsonl": "ca5eca6201b956a47a2684265df1e381325cca120a7e2e57e828ed224c4ed96f",
    "runtime.json": "b402b6e9a772b4eb8da8698247ea82a7bf46dad2df98477b8382a83ed255b8f0",
    "PREDICTIONS.sha256": "ee693677750b2409b50c6dbfefb4a7b20b0a91f3ef7469b5c9eca258911b9465",
}
PANEL = {
    "blind.jsonl": "3b5d6f027a81e16389e0a964d997b2b56506fecd733a8edc3a4cb0c92afd4c33",
    "native.jsonl": "ebf36835ebe35e0573b3b7d99bd095a3ed282efae712427a9fec8d3e59ad2f64",
    "images.jsonl": "271c89cb61d11227eac17de4357c5c2389bdbf887cd6fd9a51b24acef7466072",
    "reference.jsonl": "1986cf5579c85a3da0507822c5ea5eda16aefab37d718ee7ca2554cde63587f2",
    "crosscheck.json": "5c9e2620d083aefc5ce1285cdae35d75216d72173bf5f17026f213a9d279d80c",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def pinned(folder, name, ledger):
    data = (folder / name).read_bytes()
    require(digest(data) == ledger[name], f"Different committed bytes for {name}")
    return data


def keyed(rows):
    index = {item["id"]: item for item in rows}
    require(len(index) == len(rows), "Duplicate field ID")
    return index


def ledger(folder, name, commitments):
    data = pinned(folder, name, commitments)
    return keyed([json.loads(line) for line in data.splitlines()])


def predictions(results, replica):
    # Even a replica must reproduce both prediction streams byte for byte.
    records = {track: ledger(results, track + ".jsonl", PREDICTIONS) for track in TRACKS}
    if not replica:
        pinned(results, "PREDICTIONS.sha256", PREDICTIONS)
    env = json.loads(
        (results / "runtime.json").read_bytes()
        if replica
        else pinned(results, "runtime.json", PREDICTIONS)
    )
    require(env["lock"] == LOCK, "Wrong prediction implementation")
    for name in ("cpu_arch", "system", "python", "opencv", "numpy"):
        require(isinstance(env[name], str) and env[name], "Missing runtime provenance")
    for track, rows in records.items():
        run = env[track]
        file = track + ".jsonl"
        require(
            run["calls"] == len(rows)
            and run["input"] == PANEL[file]
            and run["predictions"] == PREDICTIONS[file],
            "Inconsistent runtime ledger for " + track,
        )
        require(
            all(math.isfinite(run[k]) and run[k] >= 0 for k in ("elapsed", "cpu")),
            "Invalid time in " + track,
        )
    return records


def check_witness(event, gray, boxes):
    """Replay each literal edit against the nominated gray pixels and the shared cutoff."""
    t = event["threshold"]
    require(type(t) is int and 80 <= t <= 176, "Cutoff outside registered interval")
    cost = 0
    endpoints = []
    for name, (x, y, w, h) in zip(("first", "second"), boxes, strict=True):
        step = event[name]
        mask = gray[y:h, x:w] <= t
        seen = set()
        for op in ("remove", "insert"):
            for i, j in step[op]:
                require(x <= i < w and y <= j < h and (i, j) not in seen, "Invalid pixel edit")
                require(bool(mask[j - y, i - x]) == (op == "remove"), "Edit has wrong polarity")
                seen.add((i, j))
                mask[j - y, i - x] ^= True
        cost += len(seen)
        rows = np.nonzero(mask)[0] + y
        interval = [int(rows[2]), int(rows[-3])] if len(rows) > 4 else None
        require(
            step["t"] == 2 and step["ink"] == len(rows) and step["interval"] == interval,
            "Edited interval mismatch",
        )
        endpoints.append(interval)
    require(cost <= 2, "More than two edits across the apertures")
    if None in endpoints:
        return None
    (a, b), (c, d) = endpoints
    gap, radius = 25 * (a + b - c - d), 9 * (b - a + 1)
    return {"minus": gap - radius, "plus": gap + radius}


def check_evidence(record, gray):
    boxes = record["boxes"]
    calls = record["predictions"]
    require(
        set(calls) == set(METHODS) and all(x in (*POSITIONS, None) for x in calls.values()),
        "Missing or invalid decision",
    )
    proof = record["evidence"]
    if boxes[0][2] > boxes[1][0]:
        require(
            proof is None and all(calls[m] is None for m in METHODS[:6]),
            "Decision on overlapping apertures",
        )
        return "nonseparable"
    patches = [gray[y:h, x:w] for x, y, w, h in boxes]
    levels = {80}
    for patch in patches:
        levels.update(int(x) for x in np.unique(patch) if 80 < x <= 176)
    expected = {
        "schema": "inkproof.trimmed/1",
        "axis": "y",
        "trim": "budget",
        "budget": 2,
        "levels": [80, 176],
        "boxes": boxes,
        "position": calls["trim"],
        "hashes": [digest(p.tobytes()) for p in patches],
        "distinct_thresholds": len(levels),
    }
    require(
        all(proof[k] == v for k, v in expected.items()), "Trim receipt does not match this input"
    )
    require(
        (calls["trim"] is None or calls["trim"] == calls["trim_nominal"])
        and (calls["raw"] is None or calls["raw"] == calls["midpoint"])
        and (calls["raw4"] is None or calls["raw4"] == calls["raw"]),
        "Bounded decision contradicted by a nested condition",
    )
    if proof.get("reason") == "insufficient_ink":
        require(
            proof["status"] == "abstain"
            and calls["trim"] is None
            and check_witness(proof["undefined"], gray, boxes) is None,
            "Invalid undefined interval",
        )
        return proof["reason"]
    margins = proof["margins"]
    for name in ("minus", "plus"):
        bounds = margins[name]
        for side in ("lower", "upper"):
            event = bounds[side]
            value = check_witness(event, gray, boxes)
            require(
                value is not None and value[name] == event["value"], "Unattained recorded margin"
            )
        require(bounds["lower"]["value"] <= bounds["upper"]["value"], "Reversed margin")
    minus, plus = margins["minus"], margins["plus"]
    answer = None
    if minus["lower"]["value"] >= 0:
        answer = "super"
    elif plus["upper"]["value"] <= 0:
        answer = "sub"
    elif minus["upper"]["value"] < 0 < plus["lower"]["value"]:
        answer = "baseline"
    require(calls["trim"] == answer, "Decision disagrees with recorded limits")
    if answer is None:
        require(
            proof["status"] == "abstain" and proof["reason"] == "position_varies",
            "Unexpected abstention reason",
        )
        return proof["reason"]
    require(proof["status"] == "bounded" and "reason" not in proof, "Unexpected bounded decision")
    return "bounded"


def group_records(rows):
    grouped = defaultdict(list)
    for r in rows:
        require(r["arm"] in MINIMUM and r["set"] and r["document"], "Unknown panel membership")
        grouped[r["set"]].append(r)
    arms = {key: [] for key in MINIMUM}
    for gid, triple in sorted(grouped.items()):
        first = triple[0]
        arm = first["arm"]
        require(
            len(triple) == 3 and {x["position"] for x in triple} == set(POSITIONS),
            f"Bad position balance in {gid}",
        )
        require(
            all(x["arm"] == arm and x["blind_boxes"] == first["blind_boxes"] for x in triple),
            f"Mixed arms or unequal blind boxes in {gid}",
        )
        if arm == "matched":
            require(
                all(x["operand"] == first["operand"] for x in triple),
                f"Different operands in {gid}",
            )
        arms[arm].append(triple)
    return arms


def bind(source, results, *, replica=False):
    # Join only after confirming the two anonymous prediction files and their runtime.
    raw = predictions(results, replica)
    inputs = {track: ledger(source, track + ".jsonl", PANEL) for track in TRACKS}
    images = ledger(source, "images.jsonl", PANEL)
    truth = ledger(source, "reference.jsonl", PANEL)
    checks = keyed(json.loads(pinned(source, "crosscheck.json", PANEL)))
    require(
        all(
            list(rows) == list(truth) for rows in [*inputs.values(), *raw.values(), images, checks]
        ),
        "Missing or reordered prediction, input, image or reference",
    )
    expected = {k + ".png" for k in truth}
    require({f.name for f in (source / "images").iterdir()} == expected, "Unexpected PNG inventory")
    roles = {"p": "baseline", "sub": "sub", "msub": "sub", "sup": "super", "msup": "super"}
    for uid, r in truth.items():
        require(roles[checks[uid]["xml"]["tag"]] == r["position"], "XML label mismatch")
        data = (source / "images" / (uid + ".png")).read_bytes()
        require(digest(data) == images[uid]["png"], "Unbound image file " + uid)
        with Image.open(BytesIO(data)) as im:
            require(im.format == "PNG" and im.mode == "L", "Expected grayscale PNG")
            pixels = np.asarray(im)
        height, width = pixels.shape
        require(digest(pixels.tobytes()) == images[uid]["pixels"], "Unbound pixels " + uid)
        x0, y0, x1, y1 = r["crop"]
        split = r["split"]
        require((width, height) == (x1 - x0, y1 - y0) and 0 < split < width, "Invalid crop " + uid)
        boxes = {
            "blind": [[0, 0, split, height], [split, 0, width, height]],
            "native": [[x - x0, y - y0, w - x0, h - y0] for x, y, w, h in r["native"]],
        }
        for track in TRACKS:
            item = raw[track][uid]
            require(
                inputs[track][uid] == {"id": uid, "boxes": boxes[track]}
                and item["boxes"] == boxes[track]
                and item["png"] == images[uid]["png"],
                "Nomination differs from committed input " + uid,
            )
            r[track] = item["predictions"]
            r[track + "_boxes"] = boxes[track]
            r[track + "_reason"] = check_evidence(item, pixels)
    return group_records(truth.values())


def ratio(k, n):
    return k / n if n else None


def measure(groups, track, method):
    matrix = {k: dict.fromkeys((*POSITIONS, "abstain"), 0) for k in POSITIONS}
    complete = 0
    for triple in groups:
        right = 0
        for r in triple:
            actual, call = r["position"], r[track][method]
            matrix[actual][call or "abstain"] += 1
            right += int(call == actual)
        complete += int(right == 3)
    n = 3 * len(groups)
    correct = sum(matrix[k][k] for k in POSITIONS)
    abstain = sum(matrix[k]["abstain"] for k in POSITIONS)
    wrong = n - correct - abstain
    claims = {}
    for k in POSITIONS:
        # A call supports its own label and flags both others. A withheld
        # position withholds all three claims, including the true one.
        truth = matrix[k]
        supported = truth[k]
        withheld = truth["abstain"]
        false_flags = sum(truth.values()) - withheld - supported
        false_support = sum(matrix[q][k] for q in POSITIONS if q != k)
        claims[k] = {
            "true_support": supported,
            "false_support": false_support,
            "true_flags": n - abstain - supported - false_flags - false_support,
            "false_flags": false_flags,
            "withheld_true": withheld,
            "withheld_false": abstain - withheld,
        }
    return {
        "records": n,
        "correct": correct,
        "wrong": wrong,
        "abstain": abstain,
        "accuracy": ratio(correct, n),
        "coverage": ratio(n - abstain, n),
        "selective_accuracy": ratio(correct, n - abstain),
        "recovery": {k: ratio(matrix[k][k], sum(matrix[k].values())) for k in POSITIONS},
        "selective_by_truth": {
            k: ratio(matrix[k][k], sum(matrix[k].values()) - matrix[k]["abstain"])
            for k in POSITIONS
        },
        "complete": complete,
        "complete_rate": ratio(complete, len(groups)),
        "confusion": matrix,
        "claims": claims,
    }


def decision(arm, trim, raw):
    n = trim["records"]
    c, w = trim["correct"], trim["wrong"]
    matrix = trim["confusion"]
    enough = n >= 3 * MINIMUM[arm]
    checks = {
        "exact_90": 10 * c >= 9 * n > 0,
        "selective_98": 50 * c >= 49 * (c + w) > 0,
        **{
            "recover_" + k + "_80": 5 * matrix[k][k] >= 4 * sum(matrix[k].values()) > 0
            for k in POSITIONS
        },
        "complete_75": 4 * trim["complete"] >= 3 * (n // 3) > 0,
        "gain_15_points": 20 * (c - raw["correct"]) >= 3 * n > 0,
    }
    status = "unevaluable" if not enough else "met" if all(checks.values()) else "missed"
    return {
        "minimum_triples": MINIMUM[arm],
        "enough_triples": enough,
        "checks": checks,
        "gain_over_raw": ratio(c - raw["correct"], n),
        "status": status,
    }


def paired(groups, track):
    """Use the earlier study's sorted triples and paired multinomial multiplicities."""
    n = len(groups)
    if not n:
        return None
    values = np.array(
        [[sum(r[track][m] == r["position"] for r in g) for m in METHODS] for g in groups],
        dtype=np.int64,
    )
    counts = np.random.default_rng(SEED).multinomial(n, [1 / n] * n, size=DRAWS)
    correct = counts @ values
    trim = correct[:, METHODS.index("trim")]
    samples = {"accuracy": trim}
    for m in ("raw", "midpoint", "layout"):
        samples["delta_" + m] = trim - correct[:, METHODS.index(m)]
    samples["delta_best_simple"] = trim - correct[:, [METHODS.index(m) for m in SIMPLE]].max(axis=1)
    # The histogram retains all 4,000 draws for each marginal difference.
    # Its signed integer keys are numbers of fields, divided by 3*n for rates.
    return {
        "records_per_draw": 3 * n,
        "draw_counts_sha256": digest(counts.astype("<u4").tobytes()),
        "samples": {
            k: {
                "interval_95": np.quantile(v / (3 * n), [0.025, 0.975]).tolist(),
                "histogram": {str(int(x)): count for x, count in Counter(v).items()},
            }
            for k, v in samples.items()
        },
    }


def omit_article(groups, article, track, arm):
    omitted = {g[0]["set"] for g in groups if any(r["document"] == article for r in g)}
    kept = [g for g in groups if g[0]["set"] not in omitted]
    trim = measure(kept, track, "trim")
    raw = measure(kept, track, "raw")
    gate = decision(arm, trim, raw)
    return {
        "removed_sets": sorted(omitted),
        "triples_left": len(kept),
        "trim": {
            k: trim[k]
            for k in (
                "correct",
                "wrong",
                "abstain",
                "accuracy",
                "selective_accuracy",
                "recovery",
                "complete",
                "complete_rate",
            )
        },
        "correct_by_method": {
            m: sum(r[track][m] == r["position"] for g in kept for r in g) for m in METHODS
        },
        "gain_over_raw": gate["gain_over_raw"],
        "status_if_primary": gate["status"],
    }


def arm_report(groups, track, arm, articles):
    methods = {m: measure(groups, track, m) for m in METHODS}
    rows = [r for g in groups for r in g]
    return {
        "triples": len(groups),
        "articles": len({r["document"] for r in rows}),
        "methods": methods,
        "trim_abstentions": dict(
            Counter(r[track + "_reason"] for r in rows if r[track]["trim"] is None)
        ),
        "criteria_if_primary": decision(arm, methods["trim"], methods["raw"]),
        "bootstrap": paired(groups, track),
        "omit_article": {d: omit_article(groups, d, track, arm) for d in articles},
    }


def report(arms):
    rows = [r for gs in arms.values() for g in gs for r in g]
    articles = sorted({r["document"] for r in rows})
    tracks = {t: {k: arm_report(arms[k], t, k, articles) for k in MINIMUM} for t in TRACKS}
    status = {k: tracks["blind"][k]["criteria_if_primary"]["status"] for k in MINIMUM}
    return {
        "schema": "inkproof.script-transfer/1",
        "prediction_commit": COMMIT,
        "prediction_hashes": PREDICTIONS,
        "lock_sha256": LOCK,
        "panel_hashes": PANEL,
        "primary_track": "blind",
        "statuses": status,
        "success": all(v == "met" for v in status.values()),
        "records_per_track": len(rows),
        "articles": len(articles),
        "bootstrap_design": {"draws": DRAWS, "seed": SEED, "best_simple_choices": list(SIMPLE)},
        "track_changes": {
            arm: {
                m: sum(r["blind"][m] != r["native"][m] for g in groups for r in g) for m in METHODS
            }
            for arm, groups in arms.items()
        },
        **tracks,
    }


def missed_targets(arms):
    """Publish the exact call for every miss. Omitted methods returned the source label."""
    rows = sorted((r for groups in arms.values() for g in groups for r in g), key=lambda r: r["id"])
    for track in TRACKS:
        for row in rows:
            missed = {m: call for m, call in row[track].items() if call != row["position"]}
            if missed:
                item = {
                    k: row[k]
                    for k in ("id", "arm", "set", "document", "page", "base", "operand", "position")
                }
                yield item | {
                    "track": track,
                    "misses": missed,
                    "trim_status": row[track + "_reason"],
                }


def write_outputs(folder, stats, misses):
    def encode(row, indent=None):
        return (
            json.dumps(row, indent=indent, ensure_ascii=False, allow_nan=False, sort_keys=True)
            + "\n"
        )

    files = {"metrics.json": encode(stats, 2), "misses.jsonl": "".join(map(encode, misses))}
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        path = folder / name
        if path.exists():
            require(path.read_bytes() == text.encode(), "Refusing to replace different " + name)
    for name, text in files.items():
        path = folder / name
        if not path.exists():
            with path.open("xb") as f:
                f.write(text.encode())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="Path to the placement panel's sealed directory")
    cli.add_argument("results", type=Path, help="Directory containing predictions and runtime.json")
    cli.add_argument(
        "--replica", action="store_true", help="Allow a new runtime with identical predictions"
    )
    cli.add_argument(
        "--output", type=Path, help="Optional separate destination for metrics and misses"
    )
    opts = cli.parse_args()
    arms = bind(opts.source, opts.results, replica=opts.replica)
    stats = report(arms)
    write_outputs(opts.output or opts.results, stats, missed_targets(arms))
    for track in TRACKS:
        for arm in MINIMUM:
            section = stats[track][arm]
            s = section["methods"]["trim"]
            result = stats["statuses"][arm] if track == "blind" else "diagnostic"
            print(
                f"{track} {arm} {result}   {s['correct']}/{s['records']} correct, "
                f"{s['wrong']} wrong, {s['abstain']} withheld, "
                f"{s['complete']}/{section['triples']} complete triples"
            )
    print("Overall transfer success", stats["success"])


if __name__ == "__main__":
    main()
