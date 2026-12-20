"""Run the pinned classifier on one contiguous, zero-based slice. No references."""

from __future__ import annotations

import argparse
import os
import platform
import resource
from pathlib import Path
from time import monotonic

import assets
import engine
import ledger
import PIL
from PIL import features


def runtime():
    cpu = [
        s.partition(":")[2].strip()
        for s in Path("/proc/cpuinfo").read_text().splitlines()
        if s.startswith("model name")
    ]
    return {
        "python": platform.python_version(),
        "pillow": PIL.__version__,
        "freetype": features.version("freetype2"),
        "os": platform.release(),
        "cpu": cpu[0] if cpu else platform.machine(),
        "commit": os.environ.get("GITHUB_SHA"),
        "run": os.environ.get("GITHUB_RUN_ID"),
        "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
    }


def evaluate(query, font, infer=engine.predict):
    image, texts = ledger.unpack(query)
    original = engine.png(image)
    return [infer(original, text, engine.png(engine.render(text, font))) for text in texts]


def run(panel, queries, folder, font, out, start, count, seconds):
    if not (
        0 <= start < len(queries)
        and 1 <= count <= ledger.BLOCK * ledger.MAX_BLOCKS
        and 1 <= seconds <= 7800
    ):
        raise ValueError("Invalid slice or time limit")
    stop = min(start + count, len(queries))
    out.mkdir(parents=True, exist_ok=False)
    t0 = monotonic()
    code = ledger.identity()
    environment = runtime()
    current = start
    calls = 0
    print(f"Loading {assets.MODEL} for {panel} [{start}, {stop})", flush=True)
    with engine.server(folder, out):
        loaded = monotonic()
        probes = engine.probes(folder)
        ready = monotonic()
        print(
            f"::notice title=Jev probes::F16 probes {probes}, load {loaded - t0:.2f}s, "
            f"test {ready - loaded:.2f}s, {environment['cpu']}, code {code}",
            flush=True,
        )
        with (out / "notices.txt").open("x") as stream:
            while current < stop:
                block_start = current
                before = monotonic()
                scores = []
                try:
                    while current < stop and len(scores) < ledger.BLOCK:
                        if monotonic() >= t0 + seconds:
                            raise TimeoutError(f"Budget exhausted, resume at field {current}")
                        values = evaluate(queries[current], font)
                        scores.append(values)
                        calls += len(values)
                        current += 1
                finally:
                    if scores:
                        record = {
                            "query": ledger.PINS[panel],
                            "code": code,
                            "panel": panel,
                            "runtime": environment,
                            "start": block_start,
                            "scores": scores,
                            "probes": probes,
                            "seconds": round(monotonic() - before, 6),
                        }
                        ledger.check(record, queries, panel)
                        handle = ledger.token(record)
                        print(handle, file=stream, flush=True)
                        print(
                            f"::notice title=Jev {panel} {block_start}-{current}::{handle}",
                            flush=True,
                        )
    elapsed = monotonic() - ready
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(
        f"::notice title=Jev completed::{panel} [{start},{stop}) {calls} scores, "
        f"{elapsed:.3f}s incl. shutdown ({elapsed / calls:.3f}s per score), "
        f"{monotonic() - t0:.3f}s total, CPU {child.ru_utime + child.ru_stime:.3f}s, "
        f"peak child RSS {child.ru_maxrss / 1024:.1f} MiB",
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=tuple(ledger.PINS))
    p.add_argument("queries", type=Path)
    p.add_argument("assets", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--font", type=Path, default=Path("src/inkproof/assets/Tinos.ttf"))
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--seconds", type=int, default=600)
    args = p.parse_args()
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or PIL.__version__ != "13.0.0"
    ):
        raise RuntimeError("Expected Linux x86_64 and Pillow 13.0.0")
    queries = ledger.load(args.queries, args.panel)
    run(
        args.panel,
        queries,
        args.assets,
        engine.font_for(args.font),
        args.out,
        args.start,
        args.count,
        args.seconds,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"::notice title=Jev stopped::{type(exc).__name__} {str(exc)[:250]}", flush=True)
        raise
