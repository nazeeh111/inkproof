"""Append-only spot check file for one operator on a local filesystem."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path

from .report import Report, canonical
from .spotcheck import LABELS, SpotCheck


def arguments(commands):
    p = commands.add_parser(
        "spotcheck", help="Audit an original set of field readings using random or targeted checks."
    )
    p.add_argument("report", type=Path)
    p.add_argument("--source", type=Path, help="Bind report to the original file")
    p.add_argument(
        "--journal", type=Path, help="Append to this .jsonl journal. Required to record actions."
    )
    actions = p.add_mutually_exclusive_group()
    actions.add_argument(
        "--start",
        type=int,
        metavar="B",
        help="Fix the tolerated number of unseen errors and start a new journal",
    )
    actions.add_argument(
        "--resume",
        action="store_true",
        help="Create a new working journal from an existing report's spot check",
    )
    actions.add_argument(
        "--draw", action="store_true", help="Reserve a random field or show the pending check"
    )
    actions.add_argument(
        "--target", action="store_true", help="Choose a field with --page and --id"
    )
    actions.add_argument(
        "--judge",
        choices=LABELS,
        help="Classify the selected original claim. Specify --id and --page.",
    )
    actions.add_argument(
        "--resolve", choices=("match", "error"), help="Resolve an unclear case with --id and --page"
    )
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--id", help="Field ID for --target, --judge or --resolve")
    p.add_argument(
        "--exclude-reviewed", action="store_true", help="Exclude active edits and keeps at --start"
    )
    p.add_argument(
        "--issues", action="store_true", help="Include all error and unclear field references"
    )
    p.add_argument("-o", "--output", type=Path, help="Save the updated report as .json or .html")


@contextmanager
def _locked(path, *, new):
    # Refuse to create a missing file on resume or truncate an old one.
    flags = os.O_RDWR | (os.O_CREAT | os.O_EXCL if new else 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as log:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(log.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(log.fileno(), fcntl.LOCK_EX)
        yield log


def _read(f, report):
    lines = f.readlines()
    if not lines or any(not line.endswith(b"\n") for line in lines):
        raise ValueError(
            "Incomplete spot check journal. Preserve this file and investigate before continuing."
        )
    header, *events = map(json.loads, lines)
    if type(header) is not dict or "events" in header:
        raise ValueError("Invalid spot check header")
    if "spotcheck" in report:
        old = report["spotcheck"]
        prefix = {**header, "events": events[: len(old["events"])]}
        if canonical(old) != canonical(prefix):
            raise ValueError(
                "The supplied report and history diverge. Use a single unbroken history."
            )
    report["spotcheck"] = {**header, "events": events}
    return SpotCheck(report)


def _save(log, events):
    log.seek(0, os.SEEK_END)
    for e in events:
        log.write(canonical(e) + b"\n")
    log.flush()
    os.fsync(log.fileno())


def apply(args, report):
    new = args.start is not None or args.resume
    by_id = args.target or args.judge is not None or args.resolve is not None
    if by_id != (args.id is not None):
        raise ValueError("Use --id with --target, --judge or --resolve only")
    if args.exclude_reviewed and args.start is None:
        raise ValueError("The screened set is fixed at --start")
    if args.journal is None:
        if by_id or new or args.draw:
            raise ValueError("Recording a check requires a --journal file")
        return SpotCheck(report)
    path = args.journal
    if path.suffix != ".jsonl" or path.resolve() in {
        p.resolve() for p in (args.report, args.source) if p
    }:
        raise ValueError("Use a separate .jsonl journal")
    if args.start is not None:
        audit = SpotCheck.start(report, args.start, exclude_reviewed=args.exclude_reviewed)
    elif args.resume:
        audit = SpotCheck(report)
    with _locked(path, new=new) as log:
        if new:
            _save(log, [audit.header, *report["spotcheck"]["events"]])
        else:
            audit = _read(log, report)
            start = len(report["spotcheck"]["events"])
            if args.draw:
                audit.draw()
            elif args.target:
                audit.target(args.page, args.id)
            elif args.judge:
                audit.judge(args.page, args.id, args.judge)
            elif args.resolve:
                audit.resolve(args.page, args.id, args.resolve)
            fresh = report["spotcheck"]["events"][start:]
            if fresh:
                _save(log, fresh)
        # Before revealing any random identity verify it is durably represented.
        log.seek(0)
        return _read(log, report)


def run(args):
    report = Report.read(args.report)
    report.replay(args.source)
    if args.output is not None and (
        args.output.suffix not in {".json", ".html"}
        or args.output.resolve()
        in {p.resolve() for p in (args.report, args.source, args.journal) if p}
    ):
        raise ValueError("Use a separate JSON or HTML file for the review snapshot")
    audit = apply(args, report)
    status = audit.status()
    if audit.pending:
        (page, key), _ = audit.pending
        word = next(
            w for p in report["pages"] if p["page"] == page for w in p["words"] if w["id"] == key
        )
        status["field"] = dict(page=page, id=key, text=word["text"], box=word["box"])
    if args.issues:
        status["issues"] = list(audit.issues())
    if args.output:
        report.save(args.output)
    print(json.dumps(status, ensure_ascii=False, allow_nan=False))
