"""The inkproof command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, verify
from .report import Report, canonical


def _select(value):
    try:
        pages = []
        for piece in value.split(","):
            left, sep, right = piece.partition("-")
            start = int(left)
            stop = int(right) if sep else start
            if not 1 <= start <= stop <= 1_000_000 or stop - start > 50:
                raise ValueError
            pages.extend(range(start, stop + 1))
        if len(set(pages)) != len(pages) or len(pages) > 50:
            raise ValueError
        return pages
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use one-based pages such as 2,4-7") from exc


def parser():
    app = argparse.ArgumentParser(
        prog="inkproof", description="Review extracted text against its source pixels."
    )
    app.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = app.add_subparsers(dest="command", required=True)
    scan = commands.add_parser(
        "verify", help="Check a PDF text layer or a transcription against an image."
    )
    scan.add_argument("source", type=Path)
    scan.add_argument(
        "claims", type=Path, nargs="?", help="Boxed JSON, Tesseract TSV, ALTO XML or UTF-8 text."
    )
    scan.add_argument(
        "--coverage",
        action="store_true",
        default=None,
        help="Look for unclaimed areas outside supplied boxes.",
    )
    scan.add_argument(
        "--share-typography",
        action="store_true",
        help="Pool unlabeled marks across selected pages.",
    )
    scan.add_argument(
        "--exact-boxes", action="store_true", help="Do not search next to tight numeric boxes."
    )
    scan.add_argument("--no-adapt", action="store_true", help="Only use external font templates.")
    scan.add_argument(
        "--no-embed", action="store_true", help="Omit full pages from JSON. Witness crops remain."
    )
    scan.add_argument(
        "--compact", action="store_true", help="Omit witness planes and full-word reconstructions."
    )
    scan.add_argument(
        "--fail-on", choices=["flag", "review"], help="Exit 2 on flags, or flags and abstentions."
    )
    scan.add_argument("--dpi", type=int, default=180)
    scan.add_argument("--pages", type=_select)
    scan.add_argument(
        "-o",
        "--output",
        type=Path,
        action="append",
        help="Repeat for both .html and .json. Default is JSON on stdout.",
    )
    show = commands.add_parser("demo", help="Verify the selected two-engine stress case.")
    show.add_argument(
        "-o", "--output", type=Path, action="append", help="Default is inkproof-demo.html"
    )
    audit = commands.add_parser(
        "replay", help="Recompute recorded pixel evidence, optionally against an original file."
    )
    audit.add_argument("report", type=Path)
    audit.add_argument("--source", type=Path)
    render = commands.add_parser(
        "render", help="Reopen a saved report as a standalone HTML review."
    )
    render.add_argument("report", type=Path)
    render.add_argument("-o", "--output", type=Path, required=True)
    serve = commands.add_parser("serve", help="Start the local workbench on 127.0.0.1.")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument(
        "--report", type=Path, help="Initial JSON report instead of the demonstration"
    )
    serve.add_argument(
        "--open", action="store_true", help="Open the loopback URL in your default browser"
    )
    return app


def _write(report, targets, inputs):
    forbidden = {p.resolve() for p in inputs if p is not None}
    for target in targets:
        if target.resolve() in forbidden:
            raise ValueError("Choose an output path distinct from the inputs")
        if target.suffix not in {".html", ".json"}:
            raise ValueError("Use a .json or .html output")
    if not targets:
        sys.stdout.buffer.write(canonical(report) + b"\n")
    for target in targets:
        report.save(target)
        print(f"Wrote {target}", file=sys.stderr)
    s = report["summary"]
    print(
        f"{s['fields']} fields · {s['flag']} flagged · {s['abstain']} undecided · {s['supported']} supported",
        file=sys.stderr,
    )


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "verify":
            report = verify(
                args.source,
                args.claims,
                dpi=args.dpi,
                pages=args.pages,
                coverage=args.coverage,
                adapt=not args.no_adapt,
                check_edges=not args.exact_boxes,
                share_typography=args.share_typography,
                embed=not args.no_embed,
                detail=not args.compact,
            )
            _write(report, args.output or [], [args.source, args.claims])
            if args.fail_on and (
                report["summary"]["flag"]
                or (args.fail_on == "review" and report["summary"]["abstain"])
            ):
                return 2
        elif args.command == "demo":
            from .webapp import demo

            _write(demo(), args.output or [Path("inkproof-demo.html")], [])
        elif args.command == "replay":
            print(json.dumps(Report.read(args.report).replay(args.source)))
        elif args.command == "render":
            item = Report.read(args.report)
            item.replay()
            _write(item, [args.output], [args.report])
        elif args.command == "serve":
            from .webapp import server

            report = Report.read(args.report) if args.report else None
            if report is not None:
                report.replay()
            with server(args.port, report) as app:
                url = f"http://127.0.0.1:{app.server_port}/"
                print(f"InkProof · {url} · Ctrl+C to stop", flush=True)
                if args.open:
                    import webbrowser

                    webbrowser.open(url)
                app.serve_forever()
    except KeyboardInterrupt:
        return 130
    except (ValueError, TypeError, OSError, KeyError, RuntimeError, OverflowError) as exc:
        print(f"inkproof: {exc}", file=sys.stderr)
        return 1
    return 0
