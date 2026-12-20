"""Bind an independent, single-claim Jev run to the original PP crop.

The label key, neighboring text, other four PP controls and model scores
cannot enter the query. Use from a checkout. All paths refer to public
inputs except the local model cache and the destination for new records.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
from pathlib import Path
from time import monotonic

from PIL import Image
from PIL import __version__ as pillow

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "benchmarks"
sys.path[:0] = [str(HERE / "jev"), str(HERE / "aperture")]

import assets  # noqa: E402
import engine  # noqa: E402
import ledger  # noqa: E402
import predict  # noqa: E402
import project  # noqa: E402
import recover  # noqa: E402

PANELS = {"development": 600, "line": 3360}
FORMAT = "inkproof.aperture-jev/1"
FONT = ROOT / "src/inkproof/assets/Tinos.ttf"
MODEL = "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"
RESIZE = (
    "RGB on white, BGR integer bilinear v1 (centered, clamp, half up) resize"
    " to 48 high, float32 [-1,1], zero pad right to at least 320 wide"
)
ADAPTER = "4a5942dc821cb185ad82c2041750145998ecf163164979da2a4f5006bf64a74a"
PREDICT = "3b7eabde9e754ab7c79f71f2d6ed2fca9d6fa36e01d0a1653eff2f0e0c0de34f"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def publish(path, rows):
    with path.open("xb") as stream:
        for row in rows:
            stream.write(ledger.encode(row) + b"\n")
    return assets.checksum(path)


def pin_adapter():
    need(ledger.identity() == ADAPTER, "Frozen Jev code changed")
    assets.verify(Path(predict.__file__), PREDICT)
    assets.verify(FONT, assets.FONT)


def read_shard(claims, panel, part):
    # Only PP shards can supply a claim. Never look for glob matches.
    base = claims / f"{panel}-pp-{part}"
    info = json.loads((base / "runtime.json").read_bytes())
    size = PANELS[panel] // 2
    settings = info["settings"]
    need(
        info["panel"] == panel
        and info["engine"] == "pp"
        and info["part"] == part
        and info["parts"] == 2
        and info["count"] == size
        and info["input_sha256"] == predict.PANELS[panel][1]
        and settings["model_sha256"] == MODEL
        and settings["preprocess"] == RESIZE,
        "Expected a portable PP capture of the selected blind panel",
    )
    path = base / "predictions.jsonl"
    assets.verify(path, info["ledger_sha256"])
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    need(len(rows) == size, "Missing PP predictions")
    return rows, info["ledger_sha256"]


def pixels(job):
    key, path, box, checksum = job
    assets.verify(path, checksum)
    with Image.open(path) as source:
        x, y, r, b = box
        need(
            source.format == "PNG"
            and source.mode == "L"
            and all(type(v) is int for v in box)
            and 0 <= x < r <= source.width <= 4096
            and y == 0
            and 0 < b == source.height <= 512,
            f"Invalid context for {key}",
        )
        return source.crop(box)


def make_row(i, job, text, image):
    need(isinstance(text, str) and text == text.strip(), "Expected a stripped literal")
    need(text.isprintable() and len(text) <= 512, "Unrenderable literal")
    # The old two-to-four candidate contract also caps area at 4,096.
    # These one-candidate, full-size crops need their own validator.
    query = project.query(image, [text] if text else [])
    key, _, box, checksum = job
    return dict(
        index=i,
        id=key,
        inner=box,
        image_sha256=checksum,
        original_sha256=digest(image.tobytes()),
        size=list(image.size),
        text=text,
        query_sha256=digest(ledger.encode(query)),
    )


def project_row(i, job, row):
    original = row["views"]["original"]
    text = original["greedy"]["text"]
    need(isinstance(text, str), "Invalid PP output")
    result = make_row(i, job, text.strip(), pixels(job))
    need(
        all(row[k] == result[k] for k in ("id", "inner", "image_sha256", "original_sha256"))
        and original["size"] == result["size"]
        and original["sha256"] == result["original_sha256"]
        and original["cuts"] is None,
        f"PP pixels or field order changed at {i}",
    )
    return result


def project_panel(panel, claims, out):
    pin_adapter()
    jobs = predict.roster(panel)
    (even, a), (odd, b) = (read_shard(claims, panel, i) for i in (0, 1))
    rows = [project_row(i, job, (even, odd)[i % 2][i // 2]) for i, job in enumerate(jobs)]
    need(len(rows) == PANELS[panel], "Incomplete panel")
    out.mkdir(parents=True, exist_ok=False)
    metadata = dict(
        schema=FORMAT,
        panel=panel,
        count=len(rows),
        input_sha256=predict.PANELS[panel][1],
        pp_sha256=[a, b],
        empty=sum(not r["text"] for r in rows),
        claims_sha256=publish(out / "claims.jsonl", rows),
    )
    lock = publish(out / "lock.json", [metadata])
    print(f"{panel} {len(rows)} fields, {metadata['empty']} empty, lock {lock}")
    return lock


def load(panel, projection, lock):
    pin_adapter()
    need(re.fullmatch("[0-9a-f]{64}", lock), "Expected lock.json SHA-256")
    assets.verify(projection / "lock.json", lock)
    meta = json.loads((projection / "lock.json").read_bytes())
    need(
        meta["schema"] == FORMAT
        and meta["panel"] == panel
        and meta["count"] == PANELS[panel]
        and meta["input_sha256"] == predict.PANELS[panel][1],
        "Wrong projection",
    )
    path = projection / "claims.jsonl"
    assets.verify(path, meta["claims_sha256"])
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    jobs = predict.roster(panel)
    need(
        len(rows) == PANELS[panel] and sum(not row["text"] for row in rows) == meta["empty"],
        "Incorrect claim count",
    )
    for i, (job, row) in enumerate(zip(jobs, rows, strict=True)):
        expected = make_row(i, job, row["text"], pixels(job))
        need(ledger.encode(row) == ledger.encode(expected), f"Unexpected projected row {i}")
    print(f"Verified all {len(rows)} fields in {panel}, lock {lock}", flush=True)
    return jobs, rows


def schedule(panel, start, count):
    n = PANELS[panel]
    if count == 0 and start == 0:
        size = 600 if panel == "development" else 560
        return [{"start": i, "count": size} for i in range(0, n, size)]
    need(1 <= count <= 600 and 0 <= start < start + count <= n, "Invalid range")
    return [{"start": start, "count": count}]


def bind(panel, lock, rows):
    # This mapping is local to the adapter process. Original study pins,
    # unpack() and scoring behavior are left intact.
    name = f"aperture-{panel}"
    need(ledger.PINS.setdefault(name, lock) == lock, "Changed projection in this process")
    queries = [{"texts": [r["text"]] if r["text"] else []} for r in rows]
    return name, queries


def checked(record, name, queries):
    ledger.check(record, queries, name)
    runtime = record["runtime"]
    need(runtime.get("driver") == assets.checksum(Path(__file__)), "Wrong driver")
    for key in ("run", "attempt", "commit"):
        need(key in runtime, "Missing run provenance")
    needs_render_check = runtime.get("placeholder")
    lo, hi = record["start"], record["start"] + len(record["scores"])
    need(
        isinstance(needs_render_check, list)
        and all(type(i) is int and lo <= i < hi and queries[i]["texts"] for i in needs_render_check)
        and sorted(set(needs_render_check)) == needs_render_check,
        "Invalid font warnings",
    )
    if any(runtime[k] is not None for k in ("run", "attempt", "commit")):
        need(
            bool(re.fullmatch("[0-9]+", str(runtime["run"])))
            and bool(re.fullmatch("[0-9]+", str(runtime["attempt"])))
            and bool(re.fullmatch("[0-9a-f]{40}", str(runtime["commit"]))),
            "Invalid run provenance",
        )


def evaluate(job, row, font, infer=engine.predict):
    image = pixels(job)
    need(row == make_row(row["index"], job, row["text"], image), "Query changed before scoring")
    if not row["text"]:
        return []
    # Only these three arguments cross the classifier boundary.
    text = row["text"]
    source = engine.png(image.convert("RGB"))
    rendered = engine.png(engine.render(text, font))
    value = infer(source, text, rendered)
    need(engine.probability(value), "Invalid score")
    return [value]


def placeholders(texts, font):
    # A warning only. Keep the unmodified string and the original Tinos
    # render even if a glyph maps to the font's missing-character mark.
    def signature(char):
        mask = font.getmask(char)
        return mask.size, bytes(mask)

    fallback = signature(chr(0x10FFFF))
    return {c for c in set("".join(texts)) if signature(c) == fallback}


def score_blocks(
    stream,
    jobs,
    rows,
    panel,
    lock,
    environment,
    probes,
    font,
    start,
    count,
    deadline,
    infer=engine.predict,
):
    name, queries = bind(panel, lock, rows)
    engine.check_probes(probes)
    missing = placeholders([r["text"] for r in rows[start : start + count]], font)
    current = start
    while current < start + count:
        first = current
        t = monotonic()
        values = []
        try:
            while current < start + count and len(values) < ledger.BLOCK:
                if monotonic() >= deadline:
                    raise TimeoutError(f"Resume at {current}")
                values.append(evaluate(jobs[current], rows[current], font, infer))
                current += 1
        finally:
            if values:
                record = dict(
                    panel=name,
                    query=lock,
                    code=ADAPTER,
                    runtime=dict(
                        environment,
                        placeholder=[
                            i
                            for i in range(first, current)
                            if missing.intersection(rows[i]["text"])
                        ],
                    ),
                    start=first,
                    scores=values,
                    probes=probes,
                    seconds=round(monotonic() - t, 6),
                )
                checked(record, name, queries)
                token = ledger.token(record)
                print(token, file=stream, flush=True)
                print(f"::notice title=Jev {name} {first}-{current}::{token}", flush=True)


def run(panel, lock, jobs, rows, folder, out, start, count, seconds):
    need(
        platform.system() == "Linux" and platform.machine() == "x86_64" and pillow == "13.0.0",
        "Expected Linux x86_64 and Pillow 13.0.0",
    )
    import resource

    import score

    need(count > 0 and 1 <= seconds <= 10200, "Invalid time or field budget")
    schedule(panel, start, count)
    environment = dict(score.runtime(), driver=assets.checksum(Path(__file__)))
    font = engine.font_for(FONT)
    out.mkdir(parents=True, exist_ok=False)
    t0 = monotonic()
    with engine.server(folder, out):
        loaded = monotonic()
        probes = engine.probes(folder)
        ready = monotonic()
        with (out / "notices.txt").open("x") as stream:
            score_blocks(
                stream,
                jobs,
                rows,
                panel,
                lock,
                environment,
                probes,
                font,
                start,
                count,
                t0 + seconds,
            )
    saved, _ = collect([out / "notices.txt"], rows, panel, lock)
    need(set(saved) == set(range(start, start + count)), "Incomplete saved slice")
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    publish(
        out / "runtime.json",
        [
            dict(
                panel=panel,
                lock=lock,
                **environment,
                start=start,
                count=count,
                probes=probes,
                load=loaded - t0,
                probe=ready - loaded,
                elapsed=monotonic() - t0,
                child_cpu=child.ru_utime + child.ru_stime,
                peak_child_mib=child.ru_maxrss / 1024,
                notices_sha256=assets.checksum(out / "notices.txt"),
            )
        ],
    )


def collect(files, rows, panel, lock):
    name, queries = bind(panel, lock, rows)
    found = {}
    blocks = {}
    for f in files:
        text = f.read_text()
        tokens = list(ledger.PATTERN.finditer(text))
        need(tokens and len(tokens) == text.count("JEV1."), "Missing or damaged block")
        for match in tokens:
            record = ledger.decode(match[0])
            checked(record, name, queries)
            for i, values in enumerate(record["scores"], record["start"]):
                need(i not in found, f"Repeated field {i}")
                r = rows[i]
                found[i] = dict(
                    index=i,
                    id=r["id"],
                    query_sha256=r["query_sha256"],
                    original_sha256=r["original_sha256"],
                    text=r["text"],
                    placeholder=i in record["runtime"]["placeholder"],
                    status="scored" if values else "empty",
                    prob_1=values[0] if values else None,
                    block=match[1],
                    run=record["runtime"]["run"],
                    attempt=record["runtime"]["attempt"],
                    commit=record["runtime"]["commit"],
                )
            blocks[match[1]] = {k: v for k, v in record.items() if k != "scores"}
            blocks[match[1]]["count"] = len(record["scores"])
    return found, blocks


def recover_panel(rows, panel, lock, files, out, partial):
    found, blocks = collect(files, rows, panel, lock)
    gaps = recover.ranges(i for i in range(len(rows)) if i not in found)
    print(f"{len(found)}/{len(rows)} rows. Missing [start,stop) ranges {gaps}")
    if partial:
        need(out is None, "An inspection cannot export results")
        return
    need(not gaps and out is not None, "Need a full panel and a fresh output path")
    out.mkdir(parents=True, exist_ok=False)
    scored = sum(row["status"] == "scored" for row in found.values())
    pin = publish(out / "results.jsonl", [found[i] for i in range(len(rows))])
    publish(
        out / "receipt.json",
        [
            dict(
                panel=panel,
                lock=lock,
                count=len(rows),
                scored=scored,
                empty=len(rows) - scored,
                placeholder=sum(r["placeholder"] for r in found.values()),
                results_sha256=pin,
                blocks=blocks,
            )
        ],
    )
    print(f"{scored} scored, {len(rows) - scored} empty, results {pin}")


def preflight(jobs, rows):
    """Validate all renders without loading or simulating the model."""
    font = engine.font_for(FONT)
    missing = placeholders([r["text"] for r in rows], font)
    stream = hashlib.sha256()
    big = warned = empty = 0
    for job, row in zip(jobs, rows, strict=True):
        image = pixels(job)
        text = row["text"]
        stream.update(ledger.encode(project.query(image, [text] if text else [])) + b"\n")
        big += image.width * image.height > 4096
        if text:
            engine.png(engine.render(text, font))
            warned += bool(missing.intersection(text))
        else:
            empty += 1
    print(f"Native crops over 4096 pixels {big}, empty {empty}, font warnings {warned}")
    print("Ordered query digest", stream.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", choices=PANELS, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("project")
    make.add_argument("--claims", type=Path, required=True, help="Root of two downloaded PP shards")
    make.add_argument("--out", type=Path, required=True)
    plan = commands.add_parser("plan")
    verify = commands.add_parser("verify")
    verify.add_argument(
        "--render", action="store_true", help="Preflight all native crops and Tinos renders"
    )
    work = commands.add_parser("score")
    finish = commands.add_parser("recover")
    for cmd in (verify, work, finish):
        cmd.add_argument("--lock", required=True, help="SHA-256 of the published lock.json")
        cmd.add_argument(
            "--projection", type=Path, help="Directory holding claims.jsonl and lock.json"
        )
    for cmd in (plan, work):
        cmd.add_argument("--start", type=int, default=0)
        cmd.add_argument("--count", type=int, default=0)
    work.add_argument("--assets", type=Path, required=True)
    work.add_argument("--seconds", type=int, default=10200)
    work.add_argument("--out", type=Path, required=True)
    finish.add_argument("--partial", action="store_true")
    finish.add_argument("--out", type=Path)
    finish.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.action == "project":
        project_panel(args.panel, args.claims, args.out)
        return
    if args.action == "plan":
        print(ledger.encode(schedule(args.panel, args.start, args.count)).decode())
        return
    directory = args.projection or HERE / "results/aperture/jev" / args.panel / "input"
    jobs, rows = load(args.panel, directory, args.lock)
    if args.action == "verify" and args.render:
        preflight(jobs, rows)
    elif args.action == "score":
        run(
            args.panel,
            args.lock,
            jobs,
            rows,
            args.assets,
            args.out,
            args.start,
            args.count,
            args.seconds,
        )
    elif args.action == "recover":
        recover_panel(rows, args.panel, args.lock, args.files, args.out, args.partial)


if __name__ == "__main__":
    main()
