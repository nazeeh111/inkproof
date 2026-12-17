"""Offline Fort William replay. Uses only Python's standard library.

Rebuild labels, controls and pixels, then audit saved calls and every metrics leaf.
Run from the repo with python -B -m benchmarks.reproduction.boundary.
Pass --images DIR for direct comparison with freshly generated recognition PNGs.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import statistics
import struct
import zlib
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
from pathlib import Path

CATALOG = "1c79e5352d1ef560dc89410b80cd9921c5c2e5033c694beeed524c8211392792"
SCREEN = "5a323469eeced196888c51f0a9b689873bf30137ffa4fafe9b788c032427b605"
LOCK = "16081a684a0afa4fa23f793ecc1c52181f26e6b95ca11d7b81925fc46dba027b"
# Original recognition logs include timings. Use these same logs for score replay.
CAPTURE = {
    "ppocr": "2937073f0adedc81319120f241e96f90071ded5cf8db58661b930ec14a68327a",
    "tesseract": "e7fd7f2decac3136b7e194afcc5e0e7903ce59b3752782f7e0a98919939ac17d",
}
# For each original intervention sheet in filename order, hash the concatenated
# SHA-256 digests of its UTF-8 filename, PNG bytes and uncompressed L8 pixels.
SHEETS = "7f6b54a59fcbbd4567f06df46a0d90aea14c5974aeb4577e1435c5d9f82b537e"

READERS = ("ppocr", "tesseract")
NATURAL = ("controlled", *READERS)
ARMS = ("point", "halo", "dust")
BASE = ("visual", "table", "guarded")
METHODS = (*BASE, "padded")
CONTROLS = ("isolated", "central", *READERS)
NUMBER = re.compile(r"[-+−]?[.,·]?[0-9]+(?:[.,·][0-9]+)*")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def unique(pairs):
    out = {}
    for key, item in pairs:
        require(key not in out, f"duplicate {key}")
        out[key] = item
    return out


def load(path, *keys):
    if not keys:
        return json.loads(path.read_bytes(), object_pairs_hook=unique)
    rows = (json.loads(line, object_pairs_hook=unique) for line in path.read_bytes().splitlines())
    return unique((tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]], r) for r in rows)


def check(got, want, path):
    if isinstance(want, dict):
        require(isinstance(got, dict), path)
        delta = got.keys() ^ want.keys()
        require(not delta, f"{path} missing or extra: {list(delta)[:3]}")
        for name in want:
            check(got[name], want[name], f"{path}/{name}")
    elif isinstance(want, list):
        require(isinstance(got, list) and len(got) == len(want), path)
        for n, val in enumerate(want):
            check(got[n], val, f"{path}/{n}")
    else:
        match = type(got) is type(want) and got == want
        if type(want) is float and type(got) in (int, float):
            match = math.isclose(got, want, rel_tol=0, abs_tol=1e-12)
        require(match, f"{path}: {got!r} != {want!r}")


def source(folder):
    """Recover all 600 candidate identities before using the pinned catalog."""
    tsv, catalog = folder / "annotations.tsv", folder / "pages.jsonl"
    require(digest(catalog) == CATALOG and digest(tsv) == SCREEN, "pressure pins")
    pages = load(catalog, "id")
    with tsv.open(encoding="utf8") as handle:
        slots = unique(((r["page"], r["id"]), r) for r in csv.DictReader(handle, delimiter="\t"))
    for i in range(6):
        pid = f"fw-{1898 + i}-{2 * i + 2:02d}"
        expected = []
        for pos in range(100):
            d = 1 + 10 * (i % 3) + pos // 10
            h = 1 + 14 * (i // 3) + pos % 10
            q = f"d{d:02d}h{h:02d}"
            a = slots.pop((pid, q))
            require((d, h) == (int(a["row"]), int(a["column"])), (pid, q))
            text = a["visual"]
            stated = text.removesuffix("!").replace("·", ".")
            match = stated == a["external"] and bool(NUMBER.fullmatch(stated))
            if "?" in text:
                reason = "unreadable"
            elif text.endswith("!"):
                reason = "flagged" if match else "flagged-disagreement"
            else:
                reason = "accepted" if match else "disagreement"
            require(a["decision"] == reason, (pid, q, reason))
            if reason == "accepted":
                box = [int(a[k]) for k in ("left", "top", "right", "bottom")]
                expected.append(dict(id=q, box=box, text=text, row=d, column=h))
        check(pages[pid]["words"], expected, pid)
    require(not slots and len(pages) == 6, "roster")
    return pages


def corrupt(page):
    """Replay the registered random stream for this catalog's d·ddd format."""
    rng = random.Random("inkproof-2026-12-17-v1-" + page["id"])
    near = ("86", "79", "37", "85", "79", "63", "80", "12", "630", "48")
    words = page["words"]
    changed = set(rng.sample(range(len(words)), round(len(words) / 5)))
    for i, word in enumerate(words):
        text = word["text"]
        require(re.fullmatch("[0-9]·[0-9]{3}", text), text)
        foil = list(text)
        moves = [k for k in (2, 3) if text[k] != text[k + 1]]
        u = rng.random()
        if u < 0.20 and moves:
            k = rng.choice(moves)
            foil[k], foil[k + 1] = foil[k + 1], foil[k]
            kind = "transpose"
        elif u < 0.45:
            del foil[rng.choice([1])]
            kind = "omitted_mark"
        else:
            k = rng.choice([0, 2, 3, 4])
            foil[k] = rng.choice(near[int(text[k])])
            kind = "digit"
        # Trials consume a foil even when the clean string will be submitted.
        yield word["id"], ("".join(foil), kind) if i in changed else (text, "clean")


def pixels(path, pin):
    """Decode the study's pinned, non-interlaced grayscale PNGs, one byte per pixel."""
    data = path.read_bytes()
    require(sha256(data).hexdigest() == pin, f"PNG hash {path.name}")
    w, h, *fmt = struct.unpack(">IIBBBBB", data[16:29])
    require(fmt == [8, 0, 0, 0, 0], path)
    packed = bytearray()
    pos = 8
    while pos < len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        if tag == b"IDAT":
            packed.extend(data[pos + 8 : pos + 8 + size])
        pos += size + 12
    raw = zlib.decompress(packed)
    require(len(raw) == (w + 1) * h, path)
    above = bytes(w + 1)
    rows = []
    for offset in range(0, len(raw), w + 1):
        line = bytearray(raw[offset : offset + w + 1])
        mode, line[0] = line[0], 0
        require(mode in range(5), path)
        for x in range(1, w + 1):
            a, b = line[x - 1], above[x]
            if mode == 4:
                c = above[x - 1]
                da, db, dc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                predictor = a if da <= min(db, dc) else b if db <= dc else c
            else:
                predictor = (0, a, b, (a + b) // 2)[mode]
            line[x] = (line[x] + predictor) & 255
        rows.append(line[1:])
        above = line
    return rows


def otsu(patch):
    hist = Counter(b"".join(patch))
    total = sum(hist.values())
    weight = sum(k * n for k, n in hist.items())
    count = running = 0
    scores = {}
    for k in sorted(hist)[:-1]:
        count += hist[k]
        running += k * hist[k]
        scores[k] = (running * total - weight * count) ** 2 / (count * (total - count))
    return max(scores, key=scores.get, default=0)


def bounds(points):
    x, y = zip(*points, strict=True)
    return [min(x), min(y), max(x) + 1, max(y) + 1]


def neighbors(points):
    return {(x + i, y + j) for x, y in points for i in (-1, 0, 1) for j in (-1, 0, 1)}


def connected(points):
    island = {next(iter(points))}
    while (grown := points & neighbors(island)) != island:
        island = grown
    return island == points


def triplet(patch, q):
    threshold = otsu(patch)
    # Columns of foreground pixels, split at white columns into the five glyphs.
    columns = defaultdict(set)
    for y, row in enumerate(patch):
        for x, gray in enumerate(row):
            if gray <= threshold:
                columns[x].add((x, y))
    spans = [
        set().union(*(columns[x] for _, x in group))
        for _, group in groupby(enumerate(sorted(columns)), lambda pair: pair[1] - pair[0])
    ]
    if len(spans) != 5:
        return "spans"
    _, mark, *rest = spans
    heights = [b - t for _, t, _, b in map(bounds, [spans[0], *rest])]
    h = max(heights)
    if h < 12 or min(heights) < 0.60 * h:
        return "digits"
    left, top, right, bottom = bounds(mark)
    mw, mh = right - left, bottom - top
    if (
        min(mw, mh) < 2
        or max(mw, mh) > 0.42 * h
        or max(mw, mh) > 2 * min(mw, mh)
        or not connected(mark)
    ):
        return "point"
    digits = set.union(*rest)
    x0, y0, r, b = bounds(digits)
    w, height = r - left, b - y0
    y = top - y0
    if bottom > b or y <= mh or x0 <= right:
        return "overlap"
    if not 0.22 * height <= y + mh / 2 <= 0.78 * height:
        return "vertical"
    ring = sorted(
        (v - y0) * w + u - left
        for u, v in neighbors(digits) - digits
        if x0 <= u < r and y0 <= v < b
    )
    if len(ring) < len(mark):
        return "halo"
    sample = random.Random("inkproof-boundary-v1-" + q).sample(ring, len(mark))
    key = dict(
        id=q,
        offset=[left, y0, r, b],
        threshold=threshold,
        mark=[0, y, mw, y + mh],
        sample=sample,
        gray_pixels=len(mark),
    )
    black = bytearray([255]) * (w * height)
    for u, v in digits:
        black[(v - y0) * w + u - left] = 0
    point = [(v - y0) * w + u - left for u, v in mark]
    rasters, controls = {}, {}
    for arm, gray in zip(ARMS, (point, sample, [p - y * w for p in point]), strict=True):
        picture = black.copy()
        for p in gray:
            picture[p] = 170
        require(picture.count(0) == len(digits) and picture.count(170) == len(mark), (q, arm))
        # The point and dust are each a connected stamp. Every halo pixel touches ink.
        detached = {p for p in gray if p not in ring}
        require(len(detached) in (0, len(gray)), (q, arm))
        center = (min(gray) // w + max(gray) // w + 1) / (2 * height)
        controls[arm] = dict(
            isolated=bool(detached), central=bool(detached) and 0.25 <= center <= 0.75
        )
        rasters[arm] = [picture[i : i + w] for i in range(0, len(picture), w)]
    return key, rasters, controls


def rebuild(folder, data, images):
    pages = source(folder)
    coords = load(data / "coordinates.jsonl", "id")
    key = load(data / "key.jsonl", "page", "id")
    exclude = Counter()
    sites, sheets, controls, jobs = {}, {}, {}, {}
    for pid, page in pages.items():
        image = pixels(folder / page["image"], page["sha256"])
        if images is not None:
            require(digest(images / (pid + ".png")) == page["sha256"], f"source PNG {pid}")
        words = [dict(id=w["id"], box=w["box"]) for w in page["words"]]
        jobs[pid] = dict(id=pid, image=page["image"], sha256=page["sha256"], words=words)
        batch = []
        for field in page["words"]:
            q, text = field["id"], field["text"]
            x, y, r, b = field["box"]
            part = triplet([row[x:r] for row in image[y:b]], q)
            if isinstance(part, str):
                sites[pid, q] = dict(page=pid, id=q, excluded=part)
                exclude[part] += 1
            else:
                meta, rasters, controls[pid, q] = part
                sites[pid, q] = dict(page=pid, symbol=text[1], digits=text[2:], **meta)
                batch.append((q, rasters))
        width = 12 + max(len(t["point"][0]) for _, t in batch)
        height = 12 + max(len(t["point"]) for _, t in batch)
        ncol = min(8, len(batch))
        for arm in ARMS:
            name = pid + "-" + arm
            sheet = [
                bytearray([255]) * (ncol * width)
                for _ in range(math.ceil(len(batch) / ncol) * height)
            ]
            words = []
            for i, (q, rasters) in enumerate(batch):
                crop = rasters[arm]
                w, h = len(crop[0]), len(crop)
                x = (i % ncol) * width + (width - w) // 2
                y = (i // ncol) * height + (height - h) // 2
                rect = [x, y, x + w, y + h]
                for j, line in enumerate(crop):
                    sheet[y + j][x : x + w] = line
                sites[pid, q]["box"] = rect
                words.append(dict(id=q, box=rect))
            pin = coords[name]["sha256"]
            if images is not None:
                require(sheet == pixels(images / (name + ".png"), pin), f"sheet pixels {name}")
            jobs[name] = dict(id=name, image=f"images/{name}.png", sha256=pin, words=words)
            sheets[name + ".png"] = bytes.fromhex(pin) + sha256(b"".join(sheet)).digest()
    commitment = sha256()
    for filename in sorted(sheets):
        commitment.update(sha256(filename.encode()).digest() + sheets[filename])
    require(commitment.hexdigest() == SHEETS, "encoded PNG / reconstructed pixel binding")
    check(coords, jobs, "coordinates")
    check(key, sites, "key")
    summary = dict(
        candidates=len(sites),
        triplets=len(controls),
        excluded=dict(exclude),
        pages=len(jobs),
        reads=sum(len(p["words"]) for p in jobs.values()),
    )
    return summary, pages, jobs, sites, controls


def captures(reader, path, jobs):
    captured = load(path, "id")
    require(captured.keys() == jobs.keys(), f"{reader} page roster")
    outputs = {}
    for pid, job in jobs.items():
        page = captured[pid]
        require(page["engine"] == reader and page["sha256"] == job["sha256"], (reader, pid))
        words = unique((w["id"], w) for w in page["words"])
        require(words.keys() == {w["id"] for w in job["words"]}, (reader, pid, "field roster"))
        for q, w in words.items():
            c = w["confidence"]
            require(
                type(w["text"]) is str and type(c) in (float, int) and 0 <= c <= 1, (reader, pid, q)
            )
            if reader == "ppocr":
                glyphs = w["glyph_scores"]
                require(
                    len(glyphs) == len(w["text"]) and all(0 <= x <= 1 for x in glyphs),
                    (pid, q, "glyphs"),
                )
                value = round(sum(glyphs) / len(glyphs), 5) if glyphs else 0
            else:
                value = round(100 * c) / 100
            require(c == value, (reader, pid, q, "native confidence"))
            outputs[pid, q] = w
    return outputs


def validate(methods, paired, site):
    require(set(methods) == set(METHODS if paired else BASE), (site, "methods"))
    for name, m in methods.items():
        require(m["status"] in ("flag", "supported", "abstain"), (site, name, "status"))
        require(
            type(m["score"]) in (float, int) and math.isfinite(m["score"]), (site, name, "score")
        )
        require(
            m["suggestion"] is None or m["status"] == "flag" and type(m["suggestion"]) is str,
            (site, name, "suggestion"),
        )
        require(m["proposal"] is None or type(m["proposal"]) is str, (site, name, "proposal"))
    guard, table = methods["guarded"], methods["table"]
    require(guard["status"] != "supported" or table["status"] == "supported", (site, "new support"))
    if guard["guard"] is None:
        require(guard["status"] == table["status"], (site, "unexplained change"))
    else:
        require(
            guard["guard"] in ("opening", "margin") and table["status"] != "flag", (site, "guard")
        )
        alert = guard["guard"] == "margin" and guard["erased"] >= 2
        require(guard["status"] == ("flag" if alert else "abstain"), (site, "guard threshold"))


def bind(data, pages, jobs, sites, controls, ocr):
    ledger = load(data / "fields.jsonl", "page", "id", "track")
    timings = load(data / "times.jsonl", "page", "track", "method")
    tracks = defaultdict(dict)
    for pid, page in pages.items():
        words = {w["id"]: w for w in page["words"]}
        trials = dict(corrupt(page))
        for track in NATURAL + ARMS:
            paired = track in ARMS
            job = pid + "-" + track if paired else pid
            for name in METHODS if paired else BASE:
                t = timings.pop((pid, track, name))
                require(
                    t["fields"] == len(jobs[job]["words"])
                    and all(math.isfinite(t[k]) and t[k] >= 0 for k in ("cpu", "elapsed")),
                    t,
                )
            for field in jobs[job]["words"]:
                q = field["id"]
                site = pid, q, track
                row = ledger.pop(site)
                methods = row["methods"]
                validate(methods, paired, site)
                reads = {e: ocr[e][job, q]["text"] for e in READERS}
                conf = {e: ocr[e][job, q]["confidence"] for e in READERS}
                expected = dict(page=pid, track=track, **field, reads=reads, confidence=conf)
                if paired:
                    claim = sites[pid, q]["digits"]
                    truth = (sites[pid, q]["symbol"] if track == "point" else "") + claim
                    alarms = {e: reads[e] != claim for e in READERS}
                    expected["controls"] = {**controls[pid, q][track], **alarms}
                else:
                    truth = words[q]["text"]
                    if track == "controlled":
                        claim, expected["kind"] = trials[q]
                    else:
                        claim = reads[track]
                expected.update(truth=truth, claim=claim)
                check({k: v for k, v in row.items() if k != "methods"}, expected, str(site))
                require(row["confidence"] == conf, (site, "exact confidence"))
                tracks[track][pid, q] = row
    require(not timings and not ledger, "extra rows")
    return tracks


def ratio(a, b):
    return a / b if b else None


def ranked(rows, score):
    counts, wrong = Counter(), Counter()
    for r in rows:
        value = score(r)
        counts[value] += 1
        wrong[value] += r["truth"] != r["claim"]
    n, total = counts.total(), wrong.total()
    ap = spent = found = top = 0
    effort = None
    for value in sorted(counts, reverse=True):
        width, gain = counts[value], wrong[value]
        top += gain * min(1, max(0, n / 10 - spent) / width)
        if 5 * found < 4 * total <= 5 * (found + gain):
            effort = (spent + width * (4 * total / 5 - found) / gain) / n
        spent += width
        found += gain
        ap += gain * found / spent
    return dict(
        ap=ratio(ap, total),
        prevalence=ratio(total, n),
        effort_at_80=effort,
        recall_at_10=ratio(top, total),
    )


def counts(rows, name):
    table, edits = Counter(), Counter()
    for r in rows:
        m = r["methods"][name]
        wrong = r["claim"] != r["truth"]
        table[wrong, m["status"]] += 1
        if m["suggestion"] is not None:
            edits[wrong, m["suggestion"] == r["truth"]] += 1
    tp, fp = table[True, "flag"], table[False, "flag"]
    tn, fn = table[False, "supported"], table[True, "supported"]
    clean = tn + fp + table[False, "abstain"]
    n, flags, used = len(rows), tp + fp, tp + fp + tn + fn
    good = edits[False, True] + edits[True, True]
    return dict(
        n=n,
        errors=n - clean,
        clean=clean,
        flagged=flags,
        undecided=n - used,
        supported=tn + fn,
        true_flags=tp,
        false_flags=fp,
        false_support=fn,
        undecided_errors=table[True, "abstain"],
        precision=ratio(tp, flags),
        recall=ratio(tp, n - clean),
        coverage=ratio(used, n),
        selective_accuracy=ratio(tp + tn, used),
        support_error_rate=ratio(fn, tn + fn),
        suggestions=edits.total(),
        exact_repairs=good,
        suggestion_precision=ratio(good, edits.total()),
        wrong_on_clean=edits[False, False],
        wrong_on_error=edits[True, False],
        false_correction_rate=ratio(edits[False, False], clean),
    )


def draws():
    """The fixed PCG64(871) initial state and six-page multinomial inversion."""
    state = 146550696992355844387142106009124473212
    inc = 1219869759655764914410112755087707395
    for _ in range(4000):
        left = 6
        weights = []
        for bins in range(6, 1, -1):
            if left:
                state = (state * 47026247687942121848144207491837523525 + inc) % 2**128
                bits = (state ^ (state >> 64)) % 2**64
                rot = state >> 122
                u = (((bits >> rot | bits << (64 - rot)) % 2**64) >> 11) / 2**53
                for k in range(left + 1):
                    u -= math.comb(left, k) * (bins - 1) ** (left - k) / bins**left
                    if u <= 0:
                        break
                left -= k
                weights.append(k)
            else:
                weights.append(0)
        yield (*weights, left)


DRAWS = Counter(draws())


def band(pages, pairs):
    per_page = defaultdict(lambda: [0, 0])
    for page, num, den in pairs:
        per_page[page][0] += num
        per_page[page][1] += den
    values = []
    for weights, frequency in DRAWS.items():
        num = den = 0
        for page, w in zip(pages, weights, strict=True):
            a, b = per_page[page]
            num += w * a
            den += w * b
        if den:
            values.extend([num / den] * frequency)
    limits = None
    if values:
        pct = statistics.quantiles(values, n=40, method="inclusive") if len(values) > 1 else values
        limits = [pct[0], pct[-1]]
    return dict(valid=len(values), percentiles=limits)


def safety(rows):
    supports = [r for r in rows if r["methods"]["table"]["status"] == "supported"]
    wrong = [r for r in supports if r["truth"] != r["claim"]]
    correct = [r for r in supports if r["truth"] == r["claim"]]
    n, m = len(wrong), len(correct)
    lost = sum(r["methods"]["guarded"]["status"] != "supported" for r in wrong)
    kept = sum(r["methods"]["guarded"]["status"] == "supported" for r in correct)
    result = (
        "unevaluable"
        if n < 10 or m < 50
        else "met"
        if lost * 2 >= n and kept * 50 >= 49 * m
        else "missed"
    )
    return dict(
        wrong=n,
        correct=m,
        withdrawn_wrong=lost,
        retained_correct=kept,
        result=result,
        wrong_withdrawal=ratio(lost, n),
        correct_retention=ratio(kept, m),
    )


def natural(rows, pages=None):
    if not rows:
        return dict(n=0)
    out = dict(n=len(rows), errors=sum(r["truth"] != r["claim"] for r in rows))
    for name in BASE:
        out[name] = counts(rows, name) | ranked(rows, lambda r, m=name: r["methods"][m]["score"])

    def confidence(r, e):
        return (r["confidence"][e] or 0) * (-1 if r["reads"][e] == r["claim"] else 1)

    controls = {e: ranked(rows, lambda r, m=e: confidence(r, m)) for e in READERS}
    controls["grammar"] = ranked(rows, lambda r: not NUMBER.fullmatch(r["claim"]))
    controls["sum"] = ranked(rows, lambda r: sum(confidence(r, e) for e in READERS))
    controls["disagreement"] = ranked(rows, lambda r: len(set(r["reads"].values())) > 1)
    out["baselines"] = controls
    if pages:
        out["safety"] = safety(rows)
        diff = [r for r in rows if r["truth"] != r["claim"]]
        out["sensitivity"] = dict(
            recall=band(
                pages, ((r["page"], r["methods"]["guarded"]["status"] == "flag", 1) for r in diff)
            )
        )
        for key, error in (("wrong_withdrawal", True), ("correct_loss", False)):
            out["sensitivity"][key] = band(
                pages,
                (
                    (r["page"], r["methods"]["guarded"]["status"] != "supported", 1)
                    for r in rows
                    if (r["truth"] != r["claim"]) == error
                    and r["methods"]["table"]["status"] == "supported"
                ),
            )
    return out


def localized(r, name):
    if name in READERS:
        alternative = r["reads"][name]
    elif name in CONTROLS:
        return r["controls"][name]
    else:
        method = r["methods"][name]
        if method["status"] != "flag":
            return False
        alternative = method["proposal"]
    return alternative in ("." + r["claim"], "·" + r["claim"])


def target(n, hits, halo, dust, minimum):
    if n < minimum:
        return "unevaluable"
    return "met" if 10 * hits >= 7 * n and 100 * halo <= n and 100 * dust <= n else "missed"


def matched(tracks, ids, pages, minimum=None):
    n = len(ids)
    out = dict(n=n)
    locations = {}
    for name in METHODS + CONTROLS:
        values, alerts = {}, {}
        for arm in ARMS:
            rows = {k: tracks[arm][k] for k in ids}
            if name in METHODS:
                alerts[arm] = {k for k, r in rows.items() if r["methods"][name]["status"] == "flag"}
                if n:
                    values[arm + "_decisions"] = counts(rows.values(), name)
            else:
                alerts[arm] = {k for k, r in rows.items() if r["controls"][name]}
            values[arm] = len(alerts[arm])
        found = {k for k in ids if localized(tracks["point"][k], name)}
        locations[name] = found
        values.update(
            localized=len(found),
            localized_recall=ratio(len(found), n),
            all_three_correct=len(found - alerts["halo"] - alerts["dust"]),
            halo_rate=ratio(values["halo"], n),
            dust_rate=ratio(values["dust"], n),
        )
        if minimum and name == "guarded":
            guard_alerts = alerts
            out["result"] = target(n, len(found), values["halo"], values["dust"], minimum)
        out[name] = values
    if minimum:
        sites = locations["guarded"]
        comparisons = {
            "localized": (sites, set()),
            "gain_vs_padded": (sites, locations["padded"]),
            "gain_vs_table": (sites, locations["table"]),
            "halo": (guard_alerts["halo"], set()),
            "dust": (guard_alerts["dust"], set()),
        }
        out["sensitivity"] = {
            k: band(pages, ((q[0], int(q in yes) - int(q in no), 1) for q in ids))
            for k, (yes, no) in comparisons.items()
        }
    return out


def agreements(records, high=False, submitted=False):
    answer = set()
    for key, r in records.items():
        value = r["reads"]["ppocr"]
        if not value or value != r["reads"]["tesseract"] or submitted and value != r["claim"]:
            continue
        if not high or all((r["confidence"][e] or 0) >= 0.90 for e in READERS):
            answer.add(key)
    return answer


def metrics(tracks, pages):
    orig = {name: natural(list(tracks[name].values()), pages) for name in NATURAL}
    paired = {"all": matched(tracks, set(tracks["point"]), pages, 100)}
    for key, high in (("agreement", False), ("high_agreement", True)):
        common = agreements(tracks["ppocr"], high)
        orig[key] = natural([tracks["ppocr"][q] for q in common])
        ids = agreements(tracks["point"], high, True)
        paired[key] = matched(tracks, ids, pages, 30 if high else None)
    return dict(natural=orig, matched=paired)


def audit(base, images=None):
    lock = base / "boundary/lock.json"
    data = base / "results/boundary"
    raw = {e: base / f"results/captures/boundary/{e}.jsonl" for e in READERS}
    require(digest(lock) == LOCK, "study lock")
    check({e: digest(raw[e]) for e in READERS}, CAPTURE, "capture pins")
    for name, expected in load(lock).items():
        require(digest(base.parent / name) == expected, name)
    pins = dict(
        plan=LOCK,
        catalog=CATALOG,
        **CAPTURE,
        **{k: digest(data / (k + ".jsonl")) for k in ("key", "coordinates")},
    )
    summary, pages, jobs, sites, controls = rebuild(base / "pressure", data, images)
    check(load(data / "inputs.json"), dict(**summary, sha256=pins), "inputs")
    ocr = {e: captures(e, raw[e], jobs) for e in READERS}
    tracks = bind(data, pages, jobs, sites, controls, ocr)
    report = metrics(tracks, sorted(pages))
    check(load(data / "metrics.json"), report, "metrics")
    return summary, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmarks", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--images", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    summary, report = audit(args.benchmarks, args.images)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    else:
        print("Verified", summary)
        for track in NATURAL:
            s = report["natural"][track]["safety"]
            print(
                track,
                s["result"],
                f"{s['withdrawn_wrong']}/{s['wrong']} wrong supports withdrawn, "
                f"{s['retained_correct']}/{s['correct']} correct retained",
            )
        for name, subset in report["matched"].items():
            g = subset["guarded"]
            print(
                name,
                subset.get("result", "descriptive"),
                f"{g['localized']}/{subset['n']} localized, "
                f"{g['halo']} Halo and {g['dust']} Dust alerts",
            )
