"""Independent reader of the frozen InkProof field ledgers. No SDK or study imports."""

import csv
import json
import math
import random
import re
import struct
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run this checker without Python optimization. It requires assertions.")

B = Path(__file__).resolve().parents[1]
PINS = json.loads(Path(__file__).with_name("digests.json").read_bytes())

CATALOG = {
    "development": "corpus/dev.jsonl",
    "generated-dev": "sheets/dev/pages.jsonl",
    "primary": "corpus/pages.jsonl",
    "receipts": "receipts/pages.jsonl",
    "sheets": "sheets/test/pages.jsonl",
}
SIZE = {
    "development": (1, 125),
    "generated-dev": (15, 1350),
    "primary": (12, 1402),
    "receipts": (100, 924),
    "sheets": (24, 2160),
}
READERS = ("ppocr", "tesseract")
COMPARATORS = (
    "one_font",
    "residual",
    "jaccard",
    "overlap_chamfer",
    *READERS,
    "ocr_sum",
    "ocr_stack",
    "vfv",
    "vfv_export",
)
MODELS = {"independent": ["inkproof"], "ocr_stack": [*READERS], "augmented": [*READERS, "inkproof"]}
FIT = json.loads((B / "calibration.json").read_bytes())


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def check_pins(name):
    """Identify exact measurements and source files before doing any arithmetic."""
    wanted = ["freeze.json", "corpus/annotations.tsv"]
    for cohort in {name, "development", "generated-dev"}:
        wanted.extend([f"results/{cohort}/fields.jsonl", f"results/{cohort}/runtime.json"])
        wanted.extend(f"results/captures/{cohort}/{reader}.jsonl" for reader in READERS)
    if name == "primary":
        wanted.append("results/primary/vfv.jsonl")
    for file in wanted:
        assert digest(B / file) == PINS[file], f"Changed study input: {file}"


def read(file):
    return list(map(json.loads, file.read_bytes().splitlines()))


def keyed(items):
    result = {x["id"]: x for x in items}
    assert len(result) == len(items), "duplicate identifier"
    return result


def trials(page):
    """Replay the published draws separately from the collector, including unused foils."""
    # Reconstruct the published RNG stream even for unselected foils.
    rng = random.Random("inkproof-2026-12-17-v1-" + page["id"])
    population = page["words"]
    changed = rng.sample(range(len(population)), round(len(population) / 5))
    for i, w in enumerate(population):
        s = w["text"]
        assert re.fullmatch(r"[-+−]?[.,·]?[0-9]+(?:[.,·][0-9]+)*", s)
        digits = [k for k, c in enumerate(s) if c.isdecimal()]
        marks = [k for k, c in enumerate(s) if not c.isdecimal()]
        pairs = [k for k in digits if k + 1 in digits and s[k] != s[k + 1]]
        draw = rng.random()
        chars = list(s)
        if draw < 0.2 and pairs:
            k = rng.choice(pairs)
            chars[k : k + 2] = reversed(chars[k : k + 2])
            kind = "transpose"
        elif draw < 0.45 and marks:
            chars.pop(rng.choice(marks))
            kind = "omitted_mark"
        elif draw < 0.45:
            if len(s) > 1 and rng.random() < 0.65:
                chars.insert(rng.choice(digits[1:]), ".")
            else:
                chars.insert(0, "-")
            kind = "extra_mark"
        else:
            k = rng.choice(digits)
            chars[k] = rng.choice(
                ("86", "79", "37", "85", "79", "63", "80", "12", "630", "48")[int(s[k])]
            )
            kind = "digit"
        foil = "".join(chars)
        assert foil != s
        label = page["id"] + "/" + w["id"]
        first = (s, foil)[sha256(label.encode()).digest()[0] & 1]
        yield dict(
            id=w["id"],
            box=w["box"],
            truth=s,
            foil=foil,
            closed_first=first,
            claim=foil if i in changed else s,
            kind=kind if i in changed else "clean",
        )


def probability(row, model):
    a, *b = FIT[model]["coefficients"]
    return 1 / (
        1
        + math.exp(
            -a - math.fsum(w * row["scores"][key] for w, key in zip(b, MODELS[model], strict=True))
        )
    )


def integrity():
    """Check frozen files, split identities, exclusions and development-only calibration."""
    assert digest(B / "freeze.json") == PINS["freeze.json"]
    files = json.loads((B / "freeze.json").read_bytes())["files"]
    for f, h in files.items():
        assert digest(B.parent / f) == h, f
    images, families = set(), set()
    design = {}
    for name, f in CATALOG.items():
        pages = read(B / f)
        keyed(pages)
        assert len(pages) == SIZE[name][0]
        fset = {p["family"] for p in pages}
        assert families.isdisjoint(fset)
        families |= fset
        counts = Counter()
        for p in pages:
            raw = (B / f).parent.joinpath(p["image"]).read_bytes()
            assert sha256(raw).hexdigest() == p["sha256"] and p["sha256"] not in images
            images.add(p["sha256"])
            width, height = struct.unpack(">II", raw[16:24])
            keyed(p["words"])
            for t in trials(p):
                x, y, r, b = t["box"]
                assert 0 <= x < r <= width and 0 <= y < b <= height
                counts[t["kind"]] += 1
        assert counts.total() == SIZE[name][1]
        design[name] = dict(pages=len(pages), families=sorted(fset), counts=dict(counts))
    bank = {p.stem for p in (B.parent / "src/inkproof/assets").glob("*.ttf")}
    assert bank.isdisjoint(families)
    retained = {
        (p["id"], w["id"]): w
        for f in ("corpus/dev.jsonl", "corpus/pages.jsonl")
        for p in read(B / f)
        for w in p["words"]
    }
    with (B / "corpus/annotations.tsv").open(encoding="utf-8", newline="") as stream:
        annotations = list(csv.DictReader(stream, delimiter="\t"))
    statuses = Counter(a["status"] for a in annotations)
    assert statuses == dict(source=608, agreed=919, disputed=17, flagged=24)
    assert len({(a["page"], a["id"]) for a in annotations}) == len(annotations)
    for a in annotations:
        pair = a["page"], a["id"]
        if a["status"] in ("disputed", "flagged"):
            assert pair not in retained
        else:
            field = retained.pop(pair)
            assert field["text"] == a["first"]
            assert field["box"] == [int(a[k]) for k in ("x0", "y0", "x1", "y1")]
            assert a["status"] != "agreed" or a["second"] == a["first"]
    assert not retained
    dev = []
    assert FIT["inputs"].keys() == {"development", "generated-dev"}
    for name, h in FIT["inputs"].items():
        file = B / "results" / name / "fields.jsonl"
        assert digest(file) == h
        dev += [r for r in read(file) if r["track"] == "controlled"]
    gradients = {}
    for model, keys in MODELS.items():
        fit = FIT[model]
        assert fit["keys"] == keys and fit["development_only"]
        assert len(dev) == fit["support"] == 1475
        assert sum(r["claim"] != r["truth"] for r in dev) == fit["errors"] == 295
        g = [0, *fit["coefficients"][1:]]
        assert min(g) >= 0
        for r in dev:
            e = probability(r, model) - (r["truth"] != r["claim"])
            for j, x in enumerate([1] + [r["scores"][k] for k in keys]):
                g[j] += e * x
        gradients[model] = max(map(abs, g))
        assert gradients[model] < 0.001, (model, g)
    return dict(
        sha256_verified=len(files),
        distinct_images=len(images),
        design=design,
        annotations=dict(statuses),
        max_abs_gradient=gradients,
    )


def check_vfv(doc):
    """Verify provenance and recompute both VFV anomalies from the saved five similarities."""
    assert doc["upstream"] == "df7f404630f8dc68855c4e5285a873ddca7cb4d5"
    assert doc["mode"] == "pruned" and doc["denoise"] is True
    faces = [
        "Tinos",
        "Arimo",
        "Tinos-Bold",
        "Cousine",
        "IBMPlexSans",
        "IBMPlexMono",
        "SourceSerif4",
    ]
    assert doc["fonts"] == faces
    font_hash = sha256()
    for face in faces:
        font_hash.update((B.parent / "src/inkproof/assets" / (face + ".ttf")).read_bytes())
    assert font_hash.hexdigest() == doc["font_bank_sha256"]
    for w in doc["words"]:
        if w["anomaly"] is None or w["export_anomaly"] is None:
            assert w["anomaly"] is w["export_anomaly"] is None and w.get("error")
            continue
        scores = w["metrics"]
        assert scores.keys() == {
            "projection_similarity",
            "hu_similarity",
            "jaccard_similarity",
            "chamfer_similarity",
            "black_pixel_similarity",
        }
        assert all(map(math.isfinite, scores.values()))
        viewer = 1 - (scores["jaccard_similarity"] + scores["chamfer_similarity"]) / 2
        export = 1 - math.fsum(scores.values()) / len(scores)
        assert abs(w["anomaly"] - viewer) < 1e-10 and abs(w["export_anomaly"] - export) < 1e-10


def check_confidence(reader, w):
    value = w["confidence"]
    if value is None:
        return
    assert 0 <= value <= 1
    if reader == "ppocr":
        glyphs = w["glyph_scores"]
        assert all(0 <= c <= 1 for c in glyphs)
        mean = math.fsum(glyphs) / len(glyphs) if glyphs else 0
        # The adapter rounds the average to five decimal places.
        assert abs(mean - value) <= 0.000005000001
    else:
        assert abs(value * 100 - round(value * 100)) < 1e-10


def validate(name, path, captures):
    """Bind every observation to its source image, original field and exact submitted literal."""
    catalog = B / CATALOG[name]
    pages = keyed(read(catalog))
    runtime = json.loads((path / "runtime.json").read_bytes())
    rows = read(path / "fields.jsonl")
    assert digest(catalog) == runtime["catalog_sha256"]
    assert digest(path / "fields.jsonl") == runtime["field_sha256"]
    assert runtime["full_render"] is True and runtime["natural"] is (name != "generated-dev")
    tracks = ["controlled", *(READERS if runtime["natural"] else ())]
    assert len(rows) == runtime["rows"] == len(tracks) * SIZE[name][1]
    assert pages.keys() == runtime["timing"].keys()
    assert rows[0]["page"] == next(iter(pages)) and rows[0]["track"] == "controlled"
    for interval in runtime["timing"].values():
        assert all(math.isfinite(interval[t]) and interval[t] > 0 for t in ("wall_s", "cpu_s"))
    records = {(r["page"], r["track"], r["id"]): r for r in rows}
    assert len(records) == len(rows)
    ocr = {k: keyed(read(captures / (k + ".jsonl"))) for k in READERS}
    if name == "primary":
        ocr["VFV"] = keyed(read(path / "vfv.jsonl"))
    assert all(x.keys() == pages.keys() for x in ocr.values())
    missing = 0
    result = defaultdict(list)
    for pid, p in pages.items():
        assert runtime["timing"][pid]["n"] == len(p["words"])
        observed = {}
        for method, docs in ocr.items():
            doc = docs[pid]
            assert doc["engine"] == method and doc["sha256"] == p["sha256"]
            if method == "VFV":
                check_vfv(doc)
            else:
                for field in doc["words"]:
                    check_confidence(method, field)
            observed[method] = keyed(doc["words"])
            assert observed[method].keys() == keyed(p["words"]).keys()
        for t in trials(p):
            key = t["id"]
            a, b = (observed[reader][key] for reader in READERS)

            def conf(w):
                c = w["confidence"]
                assert c is None or 0 <= c <= 1
                return c or 0

            def signed(w, claim):
                return (-1 if w["text"] == claim else 1) * conf(w)

            for track in tracks:
                row = records[pid, track, key]
                assert row["family"] == p["family"] and row["condition"] == p.get(
                    "condition", p.get("kind", "other")
                )
                assert row["truth"] == t["truth"] and row["box"] == t["box"]
                s = row["scores"]
                assert s["inkproof"] == row["score"] and all(map(math.isfinite, s.values()))
                if track == "controlled":
                    assert all(row[k] == v for k, v in t.items()), (pid, key, t)
                    gap = row["closed_gap"] or 0
                    assert row["closed_tie"] == (gap == 0)
                    assert row["closed_strict"] == (
                        gap != 0 and (gap < 0) == (t["closed_first"] == t["truth"])
                    )
                    assert not row["closed_decision"] or gap
                    x, y = (signed(w, t["claim"]) for w in (a, b))
                    expected = dict(
                        ppocr=x,
                        tesseract=y,
                        ocr_sum=x + y,
                        pair_disagreement=a["text"] != b["text"],
                        raw_mismatch=row["proposal"] != t["claim"],
                        discriminant=row["projection"] != t["claim"],
                        bounded=row["bounded_reading"] != t["claim"],
                    )
                    if name == "primary":
                        word = observed["VFV"][key]
                        assert word["box"] == t["box"] and word["text"] == t["claim"]
                        missing += word["anomaly"] is None or word["export_anomaly"] is None
                        for src, dest in [("anomaly", "vfv"), ("export_anomaly", "vfv_export")]:
                            s[dest] = 0.5 if word[src] is None else word[src]
                            assert math.isfinite(s[dest])
                    for m in ("ocr_stack", "augmented"):
                        s[m] = probability(row, m)
                    assert set(COMPARATORS[: 10 if name == "primary" else 8]) <= s.keys()
                else:
                    u, v = (a, b) if track == "ppocr" else (b, a)
                    assert (row["claim"], row["confidence"]) == (u["text"], u["confidence"])
                    assert (row["other"], row["other_confidence"]) == (v["text"], v["confidence"])
                    match = bool(u["text"]) and u["text"] == v["text"]
                    assert row["agreed"] == match and row["high"] == (
                        match and min(conf(u), conf(v)) >= 0.9
                    )
                    expected = dict(
                        uncertainty=1 - conf(u),
                        other_reader=signed(v, u["text"]),
                        disagreement=u["text"] != v["text"],
                        pooled_uncertainty=1 - min(conf(u), conf(v)),
                    )
                for k, v in expected.items():
                    assert abs(s[k] - v) < 1e-8, (pid, key, k, s[k], v)
                result[track].append(row)
    if runtime["natural"]:
        for subset, k in [("agreement", "agreed"), ("high_agreement", "high")]:
            result[subset] = [r for r in result["ppocr"] if r[k]]
            for r in result[subset]:
                peer = records[r["page"], "tesseract", r["id"]]
                assert all(
                    r[z] == peer[z] for z in ("status", "score", "suggestion", "claim", "truth")
                )
    return result, runtime, missing


def ratio(a, b):
    return a / b if b else None


def decisions(rows, prefix="", normalize=False):
    def literal(text):
        return text.replace("·", ".") if normalize and text else text

    tab = Counter()
    exact = corrupt = wrong = 0
    for r in rows:
        claim, truth, suggestion = map(literal, [r["claim"], r["truth"], r[prefix + "suggestion"]])
        state = r[prefix + "status"]
        assert state in ("flag", "supported", "abstain")
        error = claim != truth
        tab[state, error] += 1
        if suggestion is not None:
            assert state == "flag"
            exact += suggestion == truth
            wrong += error and suggestion != truth
            corrupt += not error and suggestion != truth
    n = len(rows)
    tp, fp, fn, tn = tab["flag", 1], tab["flag", 0], tab["supported", 1], tab["supported", 0]
    pos = tp + fn + tab["abstain", 1]
    done = tp + fp + fn + tn
    edits = exact + corrupt + wrong
    return dict(
        n=n,
        clean=n - pos,
        errors=pos,
        flagged=tp + fp,
        true_flags=tp,
        false_flags=fp,
        supported=tn + fn,
        false_support=fn,
        undecided=n - done,
        undecided_errors=tab["abstain", 1],
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, pos),
        support_error_rate=ratio(fn, tn + fn),
        coverage=ratio(done, n),
        selective_accuracy=ratio(tp + tn, done),
        suggestions=edits,
        exact_repairs=exact,
        wrong_on_clean=corrupt,
        wrong_on_error=wrong,
        suggestion_precision=ratio(exact, edits),
        false_correction_rate=ratio(corrupt, n - pos),
    )


def error(r):
    return int(r["truth"] != r["claim"])


def rank(rows, method="inkproof", pr=None):
    """One threshold per score for AP. Fractional inspection only for workload estimates."""
    n = len(rows)
    total = sum(map(error, rows))
    a = tp = seen = top = 0
    effort = None

    def score(r):
        return r["scores"][method]

    for threshold, items in groupby(sorted(rows, key=score, reverse=True), score):
        labels = list(map(error, items))
        hits = sum(labels)
        size = len(labels)
        top += hits * min(1, max(0, (n / 10 - seen) / size))
        if tp < 0.8 * total <= tp + hits:
            effort = (seen + size * (0.8 * total - tp) / hits) / n
        seen += size
        tp += hits
        a += hits * tp / seen
        if pr is not None:
            pr.append(
                dict(
                    threshold=threshold,
                    reviewed=seen,
                    found=tp,
                    precision=tp / seen,
                    recall=ratio(tp, total),
                )
            )
    return dict(
        ap=ratio(a, total),
        prevalence=ratio(total, n),
        effort_at_80=effort,
        recall_at_10=ratio(top, total),
    )


def reliability(rows, model):
    bins = [[] for i in range(10)]
    brier = gap = 0
    for r in rows:
        p = probability(r, model)
        y = error(r)
        brier += (p - y) ** 2
        bins[min(int(10 * p), 9)].append((p, y))
    hist = []
    for k, b in enumerate(bins):
        expected = math.fsum(p for p, y in b)
        observed = sum(y for p, y in b)
        gap += abs(expected - observed)
        hist.append(
            dict(
                lo=k / 10,
                hi=(k + 1) / 10,
                n=len(b),
                mean_p=ratio(expected, len(b)),
                observed=observed,
                error_rate=ratio(observed, len(b)),
            )
        )
    return dict(bins=hist, brier=ratio(brier, len(rows)), ece=ratio(gap, len(rows)))


def groups(rows, key):
    splits = defaultdict(list)
    for r in rows:
        splits[r[key]].append(r)
    return splits


def summary(rows, controlled=False):
    def basic(s):
        return dict(
            decisions=decisions(s), ranking=rank(s), empty_claims=sum(not r["claim"] for r in s)
        )

    if not rows:
        return {"decisions": decisions(rows), "reason": "Empty subset"}
    scores = rows[0]["scores"].keys()
    assert all(r["scores"].keys() == scores for r in rows)
    info = basic(rows)
    for key in ("family", "condition"):
        info[key] = {k: basic(s) for k, s in groups(rows, key).items()}
    info["warnings"] = dict(Counter(w for r in rows for w in r["warnings"]))
    info["methods"] = {key: rank(rows, key) for key in scores}
    info["calibration"] = reliability(rows, "independent")
    if not controlled:
        info["mapping_mid_dot_to_period"] = decisions(rows, normalize=True)
    else:
        for m in ("ocr_stack", "augmented"):
            info[m + "_calibration"] = reliability(rows, m)
        info["by_error"] = {k: decisions(s) for k, s in groups(rows, "kind").items()}
        info["ablation_no_adaptation"] = decisions(rows, "unadapted_")
        info["plus_one_pixel"] = decisions(rows, "shifted_")
        shifts = [r for r in rows if r["status"] != r["shifted_status"]]
        info["plus_one_pixel"].update(
            changed=len(shifts),
            decisions_flipped=sum(
                "abstain" not in (r["status"], r["shifted_status"]) for r in shifts
            ),
            suggestions_changed=sum(r["suggestion"] != r["shifted_suggestion"] for r in rows),
            changed_to_abstain=sum(r["shifted_status"] == "abstain" for r in shifts),
            changes_from_abstain=sum(r["status"] == "abstain" for r in shifts),
        )
        info["proposal_errors"] = {
            k: sum(r["truth"] != r[k] for r in rows)
            for k in ("proposal", "projection", "bounded_reading")
        }
        info["strongest_comparator"] = max(
            (m for m in COMPARATORS if m in scores), key=lambda k: info["methods"][k]["ap"]
        )
        n = len(rows)
        chosen = [r for r in rows if r["closed_decision"]]
        correct = sum(r["closed_strict"] for r in rows)
        info["closed_pair"] = dict(
            n=n,
            strict_correct=correct,
            strict_accuracy=correct / n,
            decisions=len(chosen),
            coverage=len(chosen) / n,
            ties=sum(r["closed_tie"] for r in rows),
            selective_accuracy=ratio(sum(r["closed_strict"] for r in chosen), len(chosen)),
        )
    if 2 <= len(info["family"]) <= 15:
        info["leave_one_out"] = {
            f: {m: rank([r for r in rows if r["family"] != f], m)["ap"] for m in scores}
            for f in info["family"]
        }
    return info


def bootstrap(rows, merged=False):
    """Use one weighted score histogram per family. Rescore unique multiplicities."""
    import numpy as np

    def label(r):
        f = r["family"]
        if f == "cord-v2":
            return r["page"]
        return "weather" if merged and f in ("quarter", "observatory") else f

    names = sorted(set(map(label, rows)))
    k = len(names)
    assert k >= 2
    rng = np.random.default_rng(19387)
    draws = rng.multinomial(k, [1 / k] * k, size=4000)
    weights, indices = np.unique(draws, axis=0, return_inverse=True)
    loc = [names.index(label(r)) for r in rows]

    def interval(stat):
        values = stat[indices].ravel()
        ok = values[np.isfinite(values)]
        low, high = map(float, np.quantile(ok, [0.025, 0.975])) if len(ok) else (None, None)
        return dict(draws=len(values), valid=len(ok), low=low, high=high)

    def divide(x, y):
        return np.divide(x, y, where=y > 0, out=np.full(y.shape, np.nan))

    def ap(method):
        values = [r["scores"][method] for r in rows]
        order = {v: i for i, v in enumerate(sorted(set(values), reverse=True))}
        hist = np.zeros((k, len(order), 2), dtype=float)
        for i, (r, v) in enumerate(zip(rows, values, strict=True)):
            hist[loc[i], order[v], error(r)] += 1
        accum = hist.sum(2).cumsum(1)
        pos = hist[:, :, 1].copy()
        cumpos = pos.cumsum(1)
        pieces = []
        for start in range(0, len(weights), 256):
            w = weights[start : start + 256].astype(float)
            hits = w @ cumpos
            count = w @ accum
            mass = (w @ pos) * hits / np.maximum(count, 1.0)
            pieces.append(divide(mass.sum(1), hits[:, -1]))
        return np.concatenate(pieces)

    columns = {m: ap(m) for m in rows[0]["scores"]}
    x = columns["inkproof"]
    info = dict(
        clusters=names,
        seed=19387,
        draws=4000,
        ap={m: interval(a) for m, a in columns.items()},
        paired_gain={m: interval(x - a) for m, a in columns.items() if m != "inkproof"},
    )
    # Deployment stacks containing InkProof and ablations cannot be independent comparators.
    rivals = [a for m, a in columns.items() if m in COMPARATORS]
    if rivals:
        info["gain_over_max"] = interval(x - np.maximum.reduce(rivals))
    counts = np.zeros((k, 6))
    for i, r in enumerate(rows):
        flagged = r["status"] == "flag"
        done = r["status"] != "abstain"
        bad = error(r)
        counts[loc[i]] += [1, done, bad, flagged, flagged and bad, done and (bad == flagged)]
    n, d, y, f, tp, good = (weights @ counts).T
    for key, num, den in (
        ("precision", tp, f),
        ("recall", tp, y),
        ("coverage", d, n),
        ("selective_accuracy", good, d),
    ):
        info[key] = interval(divide(num, den))
    return info


def evaluate(name, path, captures):
    data, runtime, missing = validate(name, path, captures)
    out = {}
    for track, rows in data.items():
        obj = summary(rows, track == "controlled")
        if len({r["page"] if name == "receipts" else r["family"] for r in rows}) >= 2:
            obj["series_intervals"] = bootstrap(rows)
            if "quarter" in obj["family"]:
                obj["merged_weather"] = bootstrap(rows, merged=True)
        out[track] = obj
    p0 = data["controlled"][0]["page"]
    times = runtime["timing"]
    tail = [v for k, v in times.items() if k != p0]
    n = sum(v["n"] for v in tail)
    out["throughput"] = dict(
        first_page=p0,
        first_seconds=times[p0]["wall_s"],
        all_seconds=sum(v["wall_s"] for v in times.values()),
        peak_process_mib=runtime["max_rss_mib"],
        steady_wall_fields_s=ratio(n, sum(v["wall_s"] for v in tail)),
        steady_cpu_fields_s=ratio(n, sum(v["cpu_s"] for v in tail)),
    )
    if name == "primary":
        out["vfv"] = dict(failures=missing, sha256=digest(path / "vfv.jsonl"))
        out["targets"] = targets(out)
    return out, data


def targets(out):
    """Apply the eight prespecified decisions encoded in metrics.json."""
    c = out["controlled"]
    d = c["decisions"]
    a = out["agreement"]["decisions"]
    return dict(
        scope=d["n"] >= 500 and len(c["family"]) >= 5,
        primary_ranking=c["ranking"]["ap"] >= 0.90
        and c["series_intervals"]["gain_over_max"]["low"] > 0,
        safe_alerting=(d["precision"] or 0) >= 0.98
        and d["recall"] >= 0.70
        and d["false_correction_rate"] <= 0.005,
        selective_reliability=(d["selective_accuracy"] or 0) >= 0.99 and d["coverage"] >= 0.50,
        review_effort=c["ranking"]["effort_at_80"] <= 0.25,
        calibration=c["calibration"]["ece"] <= 0.05,
        throughput=out["throughput"]["steady_wall_fields_s"] >= 10,
        natural_consensus=None
        if a["errors"] < 30
        else a["recall"] >= 0.5 and (a["precision"] or 0) >= 0.95,
    )


def compare(ours, theirs, path=""):
    if isinstance(ours, dict):
        assert isinstance(theirs, dict), path
        assert ours.keys() == theirs.keys(), (path, ours.keys() ^ theirs.keys())
        return sum(compare(v, theirs[k], path + "/" + k) for k, v in ours.items())
    if isinstance(ours, list):
        assert len(ours) == len(theirs), (path, len(ours), len(theirs))
        return sum(compare(v, theirs[k], path + "/" + str(k)) for k, v in enumerate(ours))
    if isinstance(ours, float):
        assert type(theirs) in (int, float) and abs(ours - theirs) <= 1e-10, (path, ours, theirs)
    else:
        assert ours == theirs and type(ours) is type(theirs), (path, ours, theirs)
    return 1


def check(name):
    """Independently recompute the entire stored metric tree and every saved PR point."""
    check_pins(name)
    directory = B / "results" / name
    result, data = evaluate(name, directory, B / "results/captures" / name)
    metric_count = compare(result, json.loads((directory / "metrics.json").read_bytes()))
    curves = 0
    for track in ("controlled", *READERS):
        if track not in data:
            continue
        saved = json.loads((directory / (track + "-pr.json")).read_bytes())
        methods = (
            ("inkproof", "ocr_sum", "ppocr", "tesseract", "augmented")
            if track == "controlled"
            else ("inkproof",)
        )
        assert saved.keys() == set(methods)
        for method in methods:
            pr = []
            rank(data[track], method, pr)
            compare(pr, saved[method], track + "/" + method)
            curves += len(pr)
    errors_in_top_tenth = {}
    for track, rows in data.items():
        recall = result[track].get("ranking", {}).get("recall_at_10")
        errors_in_top_tenth[track] = (recall or 0) * sum(map(error, rows))
    return dict(
        matching_metric_values=metric_count,
        matching_pr_points=curves,
        ledger_sha256=digest(directory / "fields.jsonl"),
        metrics=result,
        errors_in_top_tenth=errors_in_top_tenth,
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cohort", nargs="?", default="all", choices=["all", *CATALOG])
    parser.add_argument("--json", action="store_true", help="Print all recomputed metrics")
    args = parser.parse_args()
    checks = integrity()
    chosen = CATALOG if args.cohort == "all" else [args.cohort]
    verified = {}
    for name in chosen:
        record = verified[name] = check(name)
        if not args.json:
            d = record["metrics"]["controlled"]
            print(
                f"{name}: {d['decisions']['n']} controlled fields, "
                f"AP {d['ranking']['ap']:.8f}, {record['matching_metric_values']} metric values "
                f"and {record['matching_pr_points']} PR points matched."
            )
    if args.json:
        print(
            json.dumps(
                dict(inputs=checks, verified=verified), indent=2, sort_keys=True, allow_nan=False
            )
        )


if __name__ == "__main__":
    main()
