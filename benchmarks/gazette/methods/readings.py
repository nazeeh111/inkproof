"""Commit visual readings without displaying or using any answer key."""
from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
from screen import READ
from source import HOME, check_seal, digest, require, store

TOTAL = 600
PER = 30
SHEETS = TOTAL // PER


def commit(name, files):
    paths = [HOME / p for p in files]
    require(len(paths) == len(set(paths)), "Repeated path in commitment")
    lines = "".join(f"{digest(p.read_bytes())}  {p.relative_to(HOME)}\n" for p in paths)
    target = HOME / "custody" / (name + ".sha256")
    store(target, lines)
    check_seal(target)
    print(f"{name} {digest(target.read_bytes())}")


def tokens(text):
    words = text.split()
    require(len(words) == PER, "Expect 30 observations in visual order")
    for i, word in enumerate(words, 1):
        match = READ.fullmatch(word)
        require(match, f"Invalid reading token at slot {i}")
        flags = match[2] or ""
        require(len(set(flags)) == len(flags), f"Repeated flags at slot {i}")
    return words


def save_sheet(index, text):
    check_seal("custody/REVIEW.sha256")
    require(1 <= index <= SHEETS, "Invalid sheet")
    path = HOME / f"review/readings/{index:02}.txt"
    words = tokens(text)
    content = "".join(" ".join(words[i:i+3]) + "\n" for i in range(0, PER, 3))
    store(path, content)
    print(f"Recorded {index:02}  {digest(path.read_bytes())}")


def ready():
    check_seal("custody/INITIAL_DRAW.sha256")
    commit("REVIEW", ["custody/BEFORE_TEST.sha256", "custody/INITIAL_DRAW.sha256",
                      "methods/prepare.py", "methods/source.py",
                      "source_audit/images.jsonl", "source_audit/pixels.jsonl"] +
           [f"review/sheets/{n:02}.png" for n in range(1, SHEETS + 1)])


def finish():
    check_seal("custody/REVIEW.sha256")
    paths = [f"review/readings/{n:02}.txt" for n in range(1, SHEETS + 1)]
    for p in paths:
        tokens((HOME / p).read_text(encoding="utf-8"))
    commit("OBSERVED", ["custody/REVIEW.sha256", "methods/readings.py"] + paths)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", help="ready, finish or 1-based sheet number")
    parser.add_argument("answer", nargs="?")
    args = parser.parse_args()
    if args.action == "ready":
        ready()
    elif args.action == "finish":
        finish()
    else:
        save_sheet(int(args.action), args.answer)
