"""Independent replay of the frozen standard atmosphere experiment. Python 3.10+."""

import argparse
import csv
import hashlib
import itertools
import json
import math
import re
import struct
import zlib
from collections import Counter, defaultdict
from pathlib import Path

READERS = ("ppocr", "tesseract")
TRACKS = ("bare", "marked", *READERS)
VERIFIERS = ("visual", "table", "guarded")
PINS = {
    "catalog": "5e42370a82a6493ce7512987d4ddeb30e053f17fe499a12fe921a3470a5a6ef0",
    "lock": "3abccb412b6ae29b38899362ef83c8f3932a3bd4bfa690c8f21fee4988b42cae",
    "ppocr": "c146dffa2bfaabf8fb8ece7b56e8dcad9924a9fc9ca68e58ebf8052e4e25ecf6",
    "tesseract": "9e183d2f778e484c00bbe5788ca5014d60b4ca3da13255d32e7c3a5d6832e8ef",
}
MANIFEST = "e1c486b0715b1d0c52c2da4ae4cb336d4965de3593e9dede4f9db16c4afb0826"
SCREEN = "e9c997abac89b7d86af5b9974a425687fba59e0e6a5fb491d12bbac8eb32027d"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"SHA-256 mismatch in {path}")
    return data


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate key {key}")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid_number)


def invalid_number(token):
    raise ValueError(f"Invalid JSON number {token}")


def lines(data):
    return [decode(line) for line in data.splitlines()]


def slot(text):
    digits = text.replace(".", "")
    if len(digits) == 5 and digits.isascii() and digits.isdecimal():
        if len(text) == 5 or len(text) == 6 and not text.endswith("."):
            return text.find(".")
    return None


def put(digits, i):
    if i is None:
        return None
    return digits if i == -1 else digits[:i] + "." + digits[i:]


def pixels(data, pin):
    """Decode only the pinned non-interlaced 8-bit grayscale PNGs."""
    width, height = pin["width"], pin["height"]
    require(struct.unpack(">IIBBBBB", data[16:29]) == (width, height, 8, 0, 0, 0, 0), "IHDR")
    cursor, compressed = 8, bytearray()
    while cursor < len(data):
        n, kind = struct.unpack_from(">I4s", data, cursor)
        if kind == b"IDAT":
            compressed.extend(data[cursor + 8 : cursor + 8 + n])
        cursor += n + 12
    raw = zlib.decompress(compressed)
    require(len(raw) == height * (width + 1), "PNG size")
    above = bytes(width)
    flips = bytes([0] + [255] * 255)
    rows = []
    for offset in range(0, len(raw), width + 1):
        f = raw[offset]
        delta = raw[offset + 1 : offset + width + 1]
        require(f in (1, 2, 4), "Unexpected PNG filter")
        if f == 2:
            # For bitonal input each nonzero vertical delta reverses the previous pixel.
            bits = int.from_bytes(delta.translate(flips), "big") ^ int.from_bytes(above, "big")
            row = bits.to_bytes(width, "big")
        else:
            # Bitonal Paeth copies left, except at a transition above where it copies up.
            # Nonzero residuals (+1 or -1 modulo 256) fix the output to black or white.
            events = delta
            if f == 4:
                up = int.from_bytes(above, "big")
                events = ((up ^ (up >> 8)) | int.from_bytes(delta, "big")).to_bytes(width, "big")
            row = bytearray(width)
            start = None
            for hit in re.finditer(rb"[^\x00]", events):
                x = hit.start()
                white = (delta[x] or above[x]) == 255
                if white and start is None:
                    start = x
                elif not white and start is not None:
                    row[start:x] = b"\xff" * (x - start)
                    start = None
            if start is not None:
                row[start:] = b"\xff" * (width - start)
        rows.append(row)
        above = row
    image = b"".join(rows)
    require(hashlib.sha256(image).hexdigest() == pin["pixels_sha256"], "Decoded pixels")
    require(set(image) == {0, 255}, "Non-bitonal scan")
    return rows


def islands(ink):
    """Find 8-connected sets of black pixels. Return exclusive bounding boxes and area."""
    remaining = set(ink)
    while remaining:
        queue = [remaining.pop()]
        for x, y in queue:
            for p in itertools.product(range(x - 1, x + 2), range(y - 1, y + 2)):
                if p in remaining:
                    remaining.remove(p)
                    queue.append(p)
        xs, ys = zip(*queue, strict=True)
        yield min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(queue)


def component(ink):
    items = list(islands(ink))
    if not 5 <= len(items) <= 199:
        return None
    scale = sorted(b - y for x, y, r, b, n in items)[-3]
    digits = [
        (x, r, b)
        for x, y, r, b, n in items
        if 0.62 * scale <= b - y <= 1.45 * scale and n >= 0.045 * scale**2 and r - x < 1.1 * scale
    ]
    if scale < 7 or len(digits) != 5:
        return None
    baseline = sorted(b for x, r, b in digits)[2]
    dots = [
        sum(a < x for a, _, _ in digits)
        for x, y, r, b, n in items
        if n >= max(2, 0.003 * scale**2)
        and max(r - x, b - y) <= 0.38 * scale
        and 0.42 <= (r - x) / (b - y) <= 1.9
        and abs(b - baseline) <= 0.20 * scale
        and all(r <= a or x >= end for a, end, _ in digits)
    ]
    if not dots:
        return -1
    return dots[0] if len(dots) == 1 and dots[0] < 5 else None


def projection(ink, *, shortest=False):
    """Exploratory control. Count runs of columns containing any ink."""
    spans = []
    right = -2
    for x, y in sorted(ink):
        if x > right + 1:
            spans.append([])
        spans[-1].append(y)
        right = x
    heights = [max(s) - min(s) + 1 for s in spans]
    if len(spans) == 5:
        return -1
    if len(spans) == 6:
        limit = min(heights) if shortest else sum(sorted(heights)[2:4]) / 4
        small = [i for i, h in enumerate(heights) if h <= limit]
        if len(small) == 1 and small[0] < 5:
            return small[0]
    return None


def shortcuts(rows):
    """Post hoc supervised controls. Train each lookup on the four other pages."""
    for key, feature in (
        ("x", lambda r: r["box"][0]),
        ("width", lambda r: r["box"][2] - r["box"][0]),
        ("leading_digit", lambda r: r["claims"]["bare"][0]),
    ):
        for page in sorted({r["page"] for r in rows}):
            votes = defaultdict(Counter)
            for r in rows:
                if r["page"] != page:
                    votes[feature(r)][slot(r["truth"])] += 1
            for r in rows:
                if r["page"] != page:
                    continue
                x = feature(r)
                tally = votes.get(x, Counter())
                if not tally and key != "leading_digit":
                    dist = min(abs(v - x) for v in votes)
                    tally = sum((votes[v] for v in votes if abs(v - x) == dist), Counter())
                best = [k for k, n in tally.items() if n == max(tally.values())]
                index = best[0] if len(best) == 1 else None
                r["extra"][key] = put(r["claims"]["bare"], index)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ledger(pairs):
    return sha("".join(f"{digest}  {name}\n" for name, digest in pairs).encode())


def screen(a, b):
    if "?" in a + b:
        return "unreadable"
    if a.endswith("!") or b.endswith("!"):
        same = a.removesuffix("!") == b.removesuffix("!")
        return "flagged" if same else "flagged-disagreement"
    if not all(re.fullmatch(r"[-+−]?[0-9]+(?:[.·][0-9]+)?", s) for s in (a, b)):
        return "nonnumeric"
    return "accepted" if a == b else "disagreement"


def screening(folder, manifest, receipt):
    def table(name, expected):
        raw = checked(folder / name, expected)
        return list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))

    initial = table("candidates.tsv", manifest["candidates_sha256"])
    final = table("annotations.tsv", receipt["annotations_sha256"])
    require(len(initial) == len(final) == 400, "Panel count")
    ordered = sorted(
        final,
        key=lambda s: sha(f"reading-v1|{s['page']}|{s['row']}|{s['column']}".encode()),
    )
    for i, r in enumerate(ordered):
        require((int(r["sheet"]), int(r["slot"])) == (1 + i // 50, 1 + i % 50), "Shuffle")
    for reader, expected in (
        ("first", manifest["first_sha256"]),
        ("second", receipt["second_sha256"]),
    ):
        hashes = []
        for offset in range(0, 400, 50):
            words = [s[reader] for s in ordered[offset : offset + 50]]
            sheet = "".join(" ".join(words[j : j + 5]) + "\n" for j in range(0, 50, 5))
            hashes.append((f"{offset // 50 + 1:02d}.txt", sha(sheet.encode())))
        require(ledger(hashes) == expected, f"{reader} reading")

    counts = Counter()
    included = defaultdict(list)
    for i, (before, entry) in enumerate(zip(initial, final, strict=True)):
        require(all(entry[k] == v for k, v in before.items()), "Candidate changed")
        page, row, col = f"ussa-{97 + i // 80:03d}", i % 80 // 4 + 1, i % 4 + 1
        name = f"r{row:02d}c{col}"
        require((entry["page"], entry["id"]) == (page, name), "Wrong site")
        require((int(entry["row"]), int(entry["column"])) == (row, col), "Wrong coordinates")
        columns = ("left", "top", "right", "bottom")
        box = [int(entry[k]) for k in columns]
        x, y, r, b = box
        require(0 <= x < r <= 2544 and 0 <= y < b <= 3296, "Crop bounds")
        stored = [int(entry["stored_" + k]) for k in columns]
        require(stored == [y, 2544 - r, b, 2544 - x], "Rotation")
        decision = screen(entry["first"], entry["second"])
        require(decision == entry["decision"], f"Screen mismatch {page} {name}")
        counts[decision] += 1
        if decision == "accepted":
            included[page].append(dict(id=name, row=row, column=col, box=box, text=entry["first"]))
    words = [w for group in included.values() for w in group]
    complete = sum(
        n == 4 for group in included.values() for n in Counter(w["row"] for w in group).values()
    )
    require(
        counts == receipt["decisions"] and complete == receipt["complete_rows"], "Screen totals"
    )
    require(sum("." in w["text"] for w in words) == receipt["accepted_periods"], "Point count")
    return included


def indexed(items, key, expected, label):
    result = unique((key(r), r) for r in items)
    require(result.keys() == set(expected), f"Wrong {label} IDs")
    return result


def controls(page, word, answers, ink):
    name, truth = word["id"], word["text"]
    digits = truth.replace(".", "")
    site_hash = hashlib.sha256(f"{page}/{name}".encode()).digest()
    injected = put(digits, 1 + (site_hash[0] & 3))
    claims = dict(bare=digits, marked=truth if "." in truth else injected)
    confidence = {}
    loc = dict(never=digits, component=put(digits, component(ink)))
    for engine in READERS:
        read = answers[engine][name]
        claims[engine], confidence[engine] = read["text"], read["confidence"]
        loc[engine] = put(digits, slot(claims[engine]))
    loc["consensus"] = loc["ppocr"] if loc["ppocr"] == loc["tesseract"] else None
    return dict(
        page=page,
        id=name,
        box=word["box"],
        truth=truth,
        claims=claims,
        confidence=confidence,
        locations=loc,
        extra={
            "projection": put(digits, projection(ink)),
            "shortest": put(digits, projection(ink, shortest=True)),
        },
    )


def source(root):
    bench = root / "benchmarks"
    folder = bench / "atmosphere"
    lock = decode(checked(bench / "decimal/lock.json", PINS["lock"]))
    for path, expected in lock.items():
        checked(root / path, expected)
    manifest = decode(checked(folder / "manifest.json", MANIFEST))
    receipt = decode(checked(folder / "agreement.json", SCREEN))
    require(receipt["catalog_sha256"] == PINS["catalog"], "Catalog commitment")
    selection = ("SELECTION.md", "regions.py", "scans.py", "sheets.py")
    hashes = [(f"release/{name}", sha((folder / name).read_bytes())) for name in selection]
    require(hashes[0][1] == manifest["selection_sha256"], "Selection")
    hashes.extend((f"blind/{name}", v["sha256"]) for name, v in manifest["sheets"].items())
    require(ledger(hashes) == manifest["opening_sha256"], "Reading sheet commitments")
    included = screening(folder, manifest, receipt)
    pages = lines(checked(folder / "pages.jsonl", PINS["catalog"]))
    by_id = indexed(pages, lambda p: p["id"], included, "catalog page")
    capture = {}
    for engine in READERS:
        path = bench / "results/captures/decimal" / (engine + ".jsonl")
        data = lines(checked(path, PINS[engine]))
        capture[engine] = indexed(data, lambda p: p["id"], included, engine)
    rows, excluded = [], []
    for pin in manifest["pages"]:
        pid = pin["id"]
        page = by_id[pid]
        require(page["words"] == included[pid], f"{pid} screened membership")
        require(all(page[k] == pin[k] for k in ("image", "sha256")), f"{pid} image")
        image = pixels(checked(folder / pin["image"], pin["sha256"]), pin)
        answers = {}
        for engine, log in capture.items():
            record = log[pid]
            require(record["sha256"] == pin["sha256"] and record["engine"] == engine, "Capture")
            ids = [w["id"] for w in page["words"]]
            answers[engine] = indexed(record["words"], lambda w: w["id"], ids, engine)
        for word in page["words"]:
            if slot(word["text"]) is None:
                excluded.append(dict(page=pid, id=word["id"], reason="grammar"))
                continue
            x, y, r, b = word["box"]
            ink = [(i, j) for j in range(y, b) for i in range(x, r) if image[j][i] == 0]
            rows.append(controls(pid, word, answers, ink))
    shortcuts(rows)
    return rows, excluded, receipt


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def natural(value):
    return type(value) is int and value >= 0


def tournament(record, digits, site):
    """Rebuild both winners from the saved losses, rival bounds and alignment vetoes."""
    losses, blocked = record["losses"], record["blocked"]
    if not losses:
        # The frozen ranker can short-circuit before rendering a field.
        require(
            record
            == dict(
                losses={},
                blocked=[],
                rivals=[],
                nominal=None,
                decision=None,
                margin=None,
                minimum=None,
            ),
            f"{site} invalid empty ranking",
        )
        return None, None
    candidates = {put(digits, i) for i in range(-1, 5)}
    require(set(losses) == candidates, f"{site} six readings")
    require(all(natural(x) for x in losses.values()), f"{site} squared errors")
    order = sorted(candidates, key=lambda s: (losses[s], s))
    first = order[0]
    margin = losses[order[1]] - losses[first]
    require(natural(record["margin"]) and record["margin"] == margin, f"{site} margin")
    rivals = indexed(record["rivals"], lambda t: t["rival"], order[1:], site)
    for name, item in rivals.items():
        gap = losses[name] - losses[first]
        lo, hi = item["lower"], item["upper"]
        require(natural(item["gap"]) and item["gap"] == gap, f"{site} rival gap")
        require(natural(lo) and (hi is None or natural(hi) and lo <= hi), f"{site} interval")
        if gap == 0:
            require(lo == hi == 0, f"{site} tie bounds")
    low = min(t["lower"] for t in rivals.values())
    high = min((t["upper"] for t in rivals.values() if t["upper"] is not None), default=None)
    require(record["minimum"] == {"lower": low, "upper": high}, f"{site} minima")
    allowed = {"short", "alignment", "touching", "digit_count", "unstable", "tie"}
    require(len(blocked) == len(set(blocked)) and set(blocked) <= allowed, f"{site} vetoes")
    require(("tie" in blocked) == (margin == 0), f"{site} tie")
    require(("unstable" in blocked) == (low < 2 and margin > 0), f"{site} instability")
    nominal = first if margin else None
    decision = None if blocked else nominal
    require(record["nominal"] == nominal and record["decision"] == decision, f"{site} winners")
    return nominal, decision


def verify_status(methods, site):
    require(set(methods) == set(VERIFIERS), f"{site} verifier names")
    for name, m in methods.items():
        require(
            set(m) == {"status", "kind", "proposal", "score", "suggestion", "guard", "erased"},
            f"{site} finding fields",
        )
        require(m["status"] in ("flag", "supported", "abstain"), f"{site} status")
        require(finite(m["score"]), f"{site} review score")
        require(m["suggestion"] is None or m["status"] == "flag", f"{site} suggestion")
        if name != "guarded":
            require(m["guard"] is None and m["erased"] is None, f"{site} misplaced guard")
    before, after = methods["table"], methods["guarded"]
    guard = after["guard"]
    if guard is None:
        require(before == after, f"{site} unexplained guard change")
        return
    require(before["status"] != "flag" and before["kind"] == "number", f"{site} guard input")
    require(after["suggestion"] is None and guard in ("margin", "opening"), f"{site} challenge")
    if guard == "opening":
        require(before["status"] == "supported" and after["erased"] is None, f"{site} opening")
        status, score = "abstain", 0.40
    else:
        require(natural(after["erased"]), f"{site} margin erasure")
        status, score = (
            ("flag", 0.78) if after["erased"] >= 2 else ("abstain", max(0, before["score"]))
        )
    require(after["status"] == status and after["score"] == score, f"{site} challenge outcome")


def bind(rows, fields):
    def site(r):
        return (r["page"], r["id"])

    saved = indexed(fields, site, map(site, rows), "field")
    require(len(rows) == len(saved), "Repeated catalog site")
    result = []
    for r in rows:
        key = site(r)
        obs = saved[key]
        for label in ("truth", "box", "claims", "confidence"):
            equal(obs[label], r[label], f"{key} {label}")
        loc = dict(r["locations"])
        for model in ("rank", "unadapted"):
            nominal, decision = tournament(obs[model], r["claims"]["bare"], (key, model))
            loc[model + "_nominal"] = nominal
            loc[model] = decision
        require(loc == obs["locations"], f"{key} locations")
        require(set(obs["methods"]) == set(TRACKS), f"{key} tracks")
        for track, methods in obs["methods"].items():
            verify_status(methods, (key, track))
        result.append(dict(**obs, extra=r["extra"]))
    return result


def runtime(rows, records):
    counts = Counter(r["page"] for r in rows)
    expected = {(p, t, m) for p in counts for t in TRACKS for m in VERIFIERS}
    expected.update((p, "positions", m) for p in counts for m in ("component", "rank", "unadapted"))
    data = indexed(records, lambda r: (r["page"], r["track"], r["method"]), expected, "runtime")
    totals = defaultdict(Counter)
    for (page, track, method), record in data.items():
        require(record["fields"] == counts[page], f"{page} timed population")
        for unit in ("elapsed", "cpu"):
            value = record[unit]
            require(finite(value) and value >= 0, f"{page} invalid timing")
            totals[f"{track}/{method}"][unit] += value
    return dict(totals)


def ratio(a, b):
    return a / b if b else None


def ranking(labels, scores):
    """AP consumes all ties. Review budgets allocate ties proportionately."""
    groups = defaultdict(list)
    for y, score in zip(labels, scores, strict=True):
        require(finite(score), "Nonfinite score")
        groups[score].append(int(y))
    total, n = sum(labels), len(labels)
    report = dict(ap=None, prevalence=ratio(total, n), recall_at_10=None, effort_at_80=None)
    if not total:
        return report
    seen = found = 0
    credit = effort = hits = 0.0
    for score in sorted(groups, reverse=True):
        batch = groups[score]
        gain, size = sum(batch), len(batch)
        hits += gain * min(1, max(0, (0.1 * n - seen) / size))
        if found < 0.8 * total <= found + gain:
            effort = seen + size * (0.8 * total - found) / gain
        found += gain
        seen += size
        credit += gain * found / seen
    report.update(ap=credit / total, recall_at_10=hits / total, effort_at_80=effort / n)
    return report


RATES = dict(
    localization=("exact_marked", "marked"),
    integer_error=("wrong_integer", "integers"),
    integer_retention=("exact_integer", "integers"),
    coverage=("decided", "n"),
    selective_accuracy=("exact", "decided"),
    accuracy=("exact", "n"),
)


def locate(rows, name, group="locations"):
    marked = ["." in r["truth"] for r in rows]
    choices = [r[group][name] for r in rows]
    table = Counter(
        (m, value is not None, value == r["truth"], value is not None and "." in value)
        for m, value, r in zip(marked, choices, rows, strict=True)
    )
    counts = dict(
        n=len(rows),
        marked=sum(marked),
        integers=len(rows) - sum(marked),
        decided=sum(v is not None for v in choices),
        exact_marked=table[True, True, True, True],
        exact_integer=table[False, True, True, False],
        wrong_integer=table[False, True, False, True],
        wrong_slot=table[True, True, False, True],
        missed_as_integer=table[True, True, False, False],
    )
    counts["exact"] = counts["exact_marked"] + counts["exact_integer"]
    for key, (a, b) in RATES.items():
        counts[key] = ratio(counts[a], counts[b])
    levels = [1 if v is None else 2 * int("." in v) for v in choices]
    counts["presence_ap"] = ranking(marked, levels)["ap"]
    return counts


def summarize_calls(rows, track, model, errors):
    data = [r["methods"][track][model] for r in rows]
    counts = Counter((bad, d["status"]) for bad, d in zip(errors, data, strict=True))
    tp, fp = counts[True, "flag"], counts[False, "flag"]
    fs, ts = counts[True, "supported"], counts[False, "supported"]
    alerts, supports = tp + fp, ts + fs
    n, clean = len(rows), len(rows) - sum(errors)
    repairs = Counter()
    localized = 0
    for bad, d, r in zip(errors, data, rows, strict=True):
        if d["suggestion"] is not None:
            repairs[bad, d["suggestion"] == r["truth"]] += 1
        localized += bad and d["status"] == "flag" and d["proposal"] == r["truth"]
    edits = sum(repairs.values())
    correct = repairs[True, True] + repairs[False, True]
    return dict(
        n=n,
        errors=sum(errors),
        clean=clean,
        flagged=alerts,
        supported=supports,
        undecided=n - alerts - supports,
        true_flags=tp,
        false_flags=fp,
        false_support=fs,
        undecided_errors=counts[True, "abstain"],
        precision=ratio(tp, alerts),
        recall=ratio(tp, sum(errors)),
        coverage=ratio(alerts + supports, n),
        selective_accuracy=ratio(tp + ts, alerts + supports),
        support_error_rate=ratio(fs, supports),
        suggestions=edits,
        exact_repairs=correct,
        suggestion_precision=ratio(correct, edits),
        wrong_on_clean=repairs[False, False],
        wrong_on_error=repairs[True, False],
        false_correction_rate=ratio(repairs[False, False], clean),
        localized=localized,
        **ranking(errors, [d["score"] for d in data]),
    )


def subset(rows, track):
    if not rows:
        return {"n": 0}
    errors = [r["truth"] != r["claims"][track] for r in rows]
    result = dict(n=len(rows), errors=sum(errors))
    for model in VERIFIERS:
        result[model] = summarize_calls(rows, track, model, errors)
    for engine in READERS:
        scores = []
        for r in rows:
            confidence = r["confidence"][engine] or 0
            scores.append(-confidence if r["claims"][track] == r["claims"][engine] else confidence)
        result[engine] = ranking(errors, scores)
    disagree = [int(r["claims"]["ppocr"] != r["claims"]["tesseract"]) for r in rows]
    result["disagreement"] = ranking(errors, disagree)
    return result


def draws():
    """PCG64 state for seed 2341. Invert the successive small binomials."""
    state = 308803477527823675641893160731032310483
    increment = 81290108206688438997649605353085671193

    def uniform():
        nonlocal state
        state = (state * 47026247687942121848144207491837523525 + increment) % (1 << 128)
        shift = state >> 122
        word = (state ^ (state >> 64)) % (1 << 64)
        rotated = (word >> shift | word << (64 - shift)) % (1 << 64)
        return (rotated >> 11) / (1 << 53)

    for _ in range(4000):
        left, counts = 5, []
        for choices in (5, 4, 3, 2):
            u = uniform() if left else 0
            for hits in range(left + 1):
                u -= math.comb(left, hits) * (choices - 1) ** (left - hits) / choices**left
                if u <= 0:
                    break
            counts.append(hits)
            left -= hits
        yield (*counts, left)


def interval(values):
    ordered = sorted(values)

    def percentile(q):
        k = (len(ordered) - 1) * q
        a, b = ordered[math.floor(k)], ordered[math.ceil(k)]
        return a + (b - a) * (k - math.floor(k))

    limits = [percentile(0.025), percentile(0.975)] if ordered else None
    return dict(valid=len(ordered), percentiles=limits)


def sensitivity(rows):
    pages = sorted({r["page"] for r in rows})
    require(len(pages) == 5, "Expected the registered five-page population")
    methods = ("rank", "rank_nominal", "component")
    counts = {
        m: [locate([r for r in rows if r["page"] == pid], m) for pid in pages] for m in methods
    }
    samples = defaultdict(list)
    for weights, multiplicity in Counter(draws()).items():
        for label, (num, den) in RATES.items():
            rates = {}
            for method, records in counts.items():
                a = sum(w * record[num] for w, record in zip(weights, records, strict=True))
                b = sum(w * record[den] for w, record in zip(weights, records, strict=True))
                rates[method] = ratio(a, b)
            a, b = rates["rank"], rates["component"]
            rates["delta"] = a - b if a is not None and b is not None else None
            for method, value in rates.items():
                series = samples[f"{method}_{label}"]
                if value is not None:
                    series.extend([value] * multiplicity)
    return {key: interval(series) for key, series in samples.items()}


def verdict(rank, nominal):
    """Test the registered thresholds as integer inequalities."""
    targets = dict(
        localization=rank["marked"] > 0 and 10 * rank["exact_marked"] >= 9 * rank["marked"],
        integer_error=rank["integers"] > 0 and 100 * rank["wrong_integer"] <= rank["integers"],
        retention=rank["integers"] > 0 and 20 * rank["exact_integer"] >= 17 * rank["integers"],
        coverage=10 * rank["decided"] >= 9 * rank["n"],
        selective=rank["decided"] > 0 and 100 * rank["exact"] >= 99 * rank["decided"],
        nominal=20 * nominal["exact"] >= 19 * nominal["n"],
    )
    if min(rank["marked"], rank["integers"]) < 150:
        return "unevaluable", targets
    return ("met" if all(targets.values()) else "missed"), targets


def agreements(rows):
    common = [
        r
        for r in rows
        if r["claims"]["ppocr"].strip() and r["claims"]["ppocr"] == r["claims"]["tesseract"]
    ]
    high = [r for r in common if all((r["confidence"][e] or 0) >= 0.9 for e in READERS)]
    return {"agreement": common, "high": high}


def vetoes(rows, name):
    vetoed = [r for r in rows if r[name]["nominal"] is not None and r[name]["decision"] is None]
    caught = sum(r[name]["nominal"] != r["truth"] for r in vetoed)
    return dict(
        withdrawn_correct=len(vetoed) - caught,
        withdrawn_errors=caught,
        blocked=dict(Counter(reason for r in rows for reason in r[name]["blocked"])),
    )


def width_ranking(rows):
    return ranking(["." in r["truth"] for r in rows], [r["box"][2] - r["box"][0] for r in rows])


def compute(rows):
    locations = {name: locate(rows, name) for name in rows[0]["locations"]}
    outcome, targets = verdict(locations["rank"], locations["rank_nominal"])
    tracks = {t: subset(rows, t) for t in TRACKS}
    tracks.update({k: subset(group, "ppocr") for k, group in agreements(rows).items()})
    return dict(
        locations=locations,
        result=outcome,
        targets=targets,
        tracks=tracks,
        width=width_ranking(rows),
        sensitivity=sensitivity(rows),
        **vetoes(rows, "rank"),
    )


def equal(actual, expected, path="metrics"):
    """Compare every leaf, distinguishing booleans, counts, floats and nulls."""
    if isinstance(expected, dict):
        require(type(actual) is dict and actual.keys() == expected.keys(), f"{path} keys")
        for key, item in expected.items():
            equal(actual[key], item, f"{path}.{key}")
    elif isinstance(expected, list):
        require(type(actual) is list and len(actual) == len(expected), f"{path} list")
        for i, item in enumerate(expected):
            equal(actual[i], item, f"{path}[{i}]")
    elif isinstance(expected, float):
        require(
            finite(actual) and abs(actual - expected) <= 1e-12, f"{path} {actual} != {expected}"
        )
    else:
        require(
            type(actual) is type(expected) and actual == expected, f"{path} {actual} != {expected}"
        )


def diagnostics(rows):
    out = {}
    for model in ("rank", "unadapted"):
        out[model] = {
            "unranked": sum(not r[model]["losses"] for r in rows),
            "strict": sum(r[model]["nominal"] is not None for r in rows),
            **vetoes(rows, model),
        }
    for track in TRACKS:
        changes = Counter()
        for r in rows:
            methods = r["methods"][track]
            original = methods["table"]["status"]
            guarded = methods["guarded"]["status"]
            if original != guarded:
                label = "error" if r["truth"] != r["claims"][track] else "clean"
                changes[f"{label} {original} to {guarded}"] += 1
        out[track + "_guard_changes"] = dict(changes)
    return out


def source_signals(rows):
    widths = defaultdict(list)
    leading = defaultdict(Counter)
    injected = Counter()
    for r in rows:
        position = str(slot(r["truth"]))
        widths[position].append(r["box"][2] - r["box"][0])
        leading[r["claims"]["bare"][0]][position] += 1
        if position == "-1":
            injected[str(slot(r["claims"]["marked"]))] += 1
    return dict(
        width_by_slot={key: [min(v), max(v)] for key, v in widths.items()},
        slots_by_leading_digit=dict(leading),
        injected_slots=dict(injected),
        shortest_misses=[
            [r["page"], r["id"], r["truth"], r["extra"]["shortest"]]
            for r in rows
            if r["truth"] != r["extra"]["shortest"]
        ],
        comma_substitutions=sum(
            "," in r["claims"]["tesseract"]
            and r["claims"]["tesseract"].replace(",", ".") == r["truth"]
            for r in rows
        ),
    )


def audit(root, results=None, *, inputs_only=False):
    rows, excluded, receipt = source(root)
    report = dict(
        screening=receipt["decisions"],
        complete_rows=receipt["complete_rows"],
        eligible=len(rows),
        excluded=excluded,
        true_positions=dict(Counter(str(slot(r["truth"])) for r in rows)),
        literal_correct={e: sum(r["claims"][e] == r["truth"] for r in rows) for e in READERS},
        common={k: len(group) for k, group in agreements(rows).items()},
        post_hoc={name: locate(rows, name, "extra") for name in rows[0]["extra"]},
        signals=source_signals(rows),
    )
    if inputs_only:
        report["scope"] = "inputs and controls only"
        report["locations"] = {name: locate(rows, name) for name in rows[0]["locations"]}
        report["width"] = width_ranking(rows)
        return report
    if results is None:
        results = root / "benchmarks/results/decimal"
    equal(
        decode((results / "inputs.json").read_bytes()), dict(pins=PINS, excluded=excluded), "inputs"
    )
    fields = (results / "fields.jsonl").read_bytes()
    assembled = bind(rows, lines(fields))
    timings = runtime(rows, lines((results / "runtime.jsonl").read_bytes()))
    metrics = compute(assembled)
    equal(decode((results / "metrics.json").read_bytes()), metrics)
    return dict(
        **report,
        scope="full ledger and metrics",
        fields_sha256=sha(fields),
        runtime=timings,
        diagnostics=diagnostics(assembled),
        **metrics,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="InkProof checkout")
    parser.add_argument("--results", type=Path, help="alternate completed decimal result directory")
    parser.add_argument("--inputs-only", action="store_true", help="omit visual ledger checks")
    parser.add_argument("--json", action="store_true", help="include all independent metrics")
    args = parser.parse_args()
    data = audit(args.root, args.results, inputs_only=args.inputs_only)
    if args.json:
        print(json.dumps(data, indent=2, sort_keys=True, allow_nan=False))
        return
    print(data["scope"], data["eligible"], "eligible", len(data["excluded"]), "excluded")
    print("Literal OCR exact", data["literal_correct"], "agreement", data["common"])
    print("Method           exact / decided / total     marked    integer errors")
    for method, v in (data["locations"] | data["post_hoc"]).items():
        print(
            f"{method:20s} {v['exact']:3d} / {v['decided']:3d} / {v['n']:3d} "
            f"{v['exact_marked']:5d}/{v['marked']} {v['wrong_integer']:5d}/{v['integers']}"
        )
    print("Width presence AP", data["width"]["ap"])
    if args.inputs_only:
        return
    print("All stored metrics match. Primary verdict", data["result"], data["targets"])
    for model in ("rank", "unadapted"):
        print(model, "fields without a ranking", data["diagnostics"][model]["unranked"])
    print(
        "Nominal errors withdrawn",
        data["withdrawn_errors"],
        "correct lost",
        data["withdrawn_correct"],
    )
    for track, subset_data in data["tracks"].items():
        if subset_data["n"]:
            for model in VERIFIERS:
                m = subset_data[model]
                print(
                    track,
                    model,
                    "true flags",
                    m["true_flags"],
                    "false flags",
                    m["false_flags"],
                    "false supports",
                    m["false_support"],
                    "localized",
                    m["localized"],
                )


if __name__ == "__main__":
    main()
