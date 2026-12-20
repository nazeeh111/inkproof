"""The inkproof command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, audit, duel, predict_mark, sufficient_window, transfer_test, verify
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
    from .checklog import arguments
    from .evidence import arguments as evidence_arguments
    from .inspection import arguments as position_arguments

    arguments(commands)
    position_arguments(commands)
    evidence_arguments(commands)
    scan = commands.add_parser(
        "verify", help="Check a PDF text layer or a transcription against an image."
    )
    scan.add_argument("source", type=Path)
    profiles = scan.add_mutually_exclusive_group()
    profiles.add_argument(
        "--guarded",
        action="store_true",
        help="Challenge table findings at crop edges and at open strokes.",
    )
    profiles.add_argument(
        "--table",
        action="store_true",
        help="Add held-out mark checks and extra typography safeguards for tables.",
    )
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
    pair = commands.add_parser("duel", help="Compare exactly two readings of a numeric crop.")
    pair.add_argument("source", type=Path)
    pair.add_argument("a", help="First literal numeric string")
    pair.add_argument("b", help="Second literal numeric string")
    pair.add_argument("--box", type=int, nargs=4, required=True, metavar=("X", "Y", "R", "B"))
    pair.add_argument(
        "--context",
        type=int,
        nargs=4,
        action="append",
        default=[],
        metavar=("X", "Y", "R", "B"),
        help="Repeat for other unlabeled numbers on the page",
    )
    pair.add_argument("--page", type=int, default=1)
    pair.add_argument("--dpi", type=int, default=180)
    box = commands.add_parser(
        "window", help="Find a sufficient rectangle in a report's fixed comparison."
    )
    box.add_argument("report", type=Path)
    box.add_argument("id", help="Word ID in this report")
    box.add_argument("--page", type=int, default=1)
    box.add_argument(
        "--source",
        type=Path,
        help="Check original bytes too. Required for a report without embedded images.",
    )
    box.add_argument(
        "--tolerance",
        type=int,
        default=0,
        help="Per-pixel luminance tolerance inside the crop (0 to 255)",
    )
    box.add_argument(
        "--certificate-only",
        action="store_true",
        help="Emit only the standalone checker input, or exit 2 on abstention",
    )
    transfer = commands.add_parser(
        "transfer", help="Exchange pixels in two equal-sized regions with identical claims."
    )
    transfer.add_argument("source", type=Path)
    transfer.add_argument("claims", type=Path)
    transfer.add_argument("first", help="First field ID")
    transfer.add_argument("second", help="Second field ID")
    transfer.add_argument("--dpi", type=int, default=180)
    forecast = commands.add_parser(
        "forecast", help="Predict a mark with the entire target region hidden."
    )
    forecast.add_argument("source", type=Path)
    forecast.add_argument(
        "boxes", type=Path, help="JSON mapping field IDs to pixel boxes. Omit all readings."
    )
    forecast.add_argument("id", help="ID of the field to withhold")
    forecast.add_argument("--page", type=int, default=1)
    forecast.add_argument("--dpi", type=int, default=180)
    opening = commands.add_parser(
        "opening", help="Inspect openings in a digit that differs from a fitted rival."
    )
    opening.add_argument("report", type=Path)
    opening.add_argument("id", help="Field with a single aligned digit substitution")
    opening.add_argument("--page", type=int, default=1)
    opening.add_argument("--source", type=Path, help="Bind to original source bytes too")
    mark = commands.add_parser(
        "mark", help="Test a localized printed mark against blank paper across 42 renderings."
    )
    mark.add_argument("source", type=Path)
    mark.add_argument("--box", type=int, nargs=4, required=True, metavar=("X", "Y", "R", "B"))
    mark.add_argument("--glyph", choices=[".", "·", ",", "-", "+"], default=".")
    mark.add_argument("--page", type=int, default=1)
    mark.add_argument("--dpi", type=int, default=180)
    samples = commands.add_parser(
        "samples",
        help="Bound changes to replicated source samples across a blend of registered views.",
    )
    samples.add_argument("report", type=Path)
    samples.add_argument("id", help="Word with a fixed comparison")
    samples.add_argument("--page", type=int, default=1)
    samples.add_argument("--source", type=Path, help="Also verify original bytes")
    samples.add_argument(
        "--pixels",
        action="store_true",
        help="Allow copies of a repeated sample to change independently",
    )
    samples.add_argument(
        "--limits",
        type=int,
        nargs=2,
        metavar=("LOW", "HIGH"),
        default=(0, 255),
        help="Allow replacement luminances only in this range",
    )
    rank = commands.add_parser(
        "rank", help="Rank two to twelve user-supplied numeric readings and test each rival."
    )
    rank.add_argument("source", type=Path)
    rank.add_argument("readings", nargs="+", metavar="TEXT")
    rank.add_argument("--box", type=int, nargs=4, required=True, metavar=("X", "Y", "R", "B"))
    rank.add_argument("--page", type=int, default=1)
    rank.add_argument("--dpi", type=int, default=180)
    rank.add_argument(
        "--context",
        type=int,
        nargs=4,
        action="append",
        default=[],
        metavar=("X", "Y", "R", "B"),
        help="Repeat for other unlabeled numbers on this page",
    )
    rank.add_argument(
        "--compact", action="store_true", help="Omit local proofs and rendering steps"
    )
    for command in (pair, box, transfer, forecast, opening, mark, samples, rank):
        command.add_argument(
            "-o", "--output", type=Path, help="Write JSON here. Default is stdout."
        )
    show = commands.add_parser("demo", help="Rerun a captured example.")
    show.add_argument("--case", choices=("relay", "aberdeen", "wells", "birr"), default="relay")
    show.add_argument(
        "-o", "--output", type=Path, action="append", help="Default is inkproof-demo.html"
    )
    audit = commands.add_parser(
        "replay", help="Recompute recorded pixel evidence, optionally against an original file."
    )
    audit.add_argument("report", type=Path)
    audit.add_argument("--source", type=Path)
    audit.add_argument(
        "--refit",
        action="store_true",
        help="Regenerate and compare all findings. Requires --source.",
    )
    render = commands.add_parser(
        "render", help="Reopen a saved report as a standalone HTML review."
    )
    render.add_argument("report", type=Path)
    render.add_argument("-o", "--output", type=Path, required=True)
    serve = commands.add_parser("serve", help="Start the local workbench on 127.0.0.1.")
    serve.add_argument("--port", type=int, default=8765)
    initial = serve.add_mutually_exclusive_group()
    initial.add_argument("--report", type=Path, help="Initial verification report JSON")
    initial.add_argument(
        "--case", choices=("relay", "aberdeen", "wells", "birr"), help="Open an example"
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


def _json_result(result, target, *inputs):
    payload = canonical(result) + b"\n"
    if not target:
        sys.stdout.buffer.write(payload)
    elif target.suffix != ".json" or any(p and p.resolve() == target.resolve() for p in inputs):
        raise ValueError("Choose a .json output distinct from the inputs")
    else:
        target.write_bytes(payload)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command in ("evidence", "read-separator", "aperture"):
            from .evidence import run

            _json_result(run(args), args.output, args.source, getattr(args, "models", None))
            return 0
        if args.command in ("positions", "script"):
            from .inspection import run

            _json_result(run(args), args.output, args.source)
            return 0
        if args.command == "spotcheck":
            from .checklog import run

            run(args)
            return 0
        if args.command == "verify":
            from .guard import verify_guarded

            process = verify_guarded if args.guarded else audit if args.table else verify
            report = process(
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
        elif args.command == "mark":
            from .marks import mark_certificate
            from .source import load

            images, _, _ = load(args.source, dpi=args.dpi, pages=[args.page])
            proof = mark_certificate(images[0].gray, args.box, args.glyph)
            _json_result(proof, args.output, args.source)
            if not proof["all_prefer_ink"]:
                return 2
        elif args.command == "forecast":
            if args.boxes.stat().st_size > 8 * 1024**2:
                raise ValueError("Use a box file up to 8 MiB")
            record = predict_mark(
                args.source,
                json.loads(args.boxes.read_bytes()),
                args.id,
                page=args.page,
                dpi=args.dpi,
            )
            _json_result(record, args.output, args.source, args.boxes)
        elif args.command == "rank":
            from .ranking import rank_numeric

            result = rank_numeric(
                args.source,
                args.box,
                args.readings,
                page=args.page,
                dpi=args.dpi,
                context_boxes=args.context,
                detail=not args.compact,
            )
            _json_result(result, args.output, args.source)
            return 2 if result["decision"] is None else 0
        elif args.command == "duel":
            result = duel(
                args.source,
                args.box,
                args.a,
                args.b,
                context_boxes=args.context,
                page=args.page,
                dpi=args.dpi,
            )
            _json_result(result, args.output, args.source)
        elif args.command in ("window", "opening", "samples"):
            r = Report.read(args.report)
            r.replay(args.source)
            target = next(
                (
                    f
                    for f in r.findings
                    if f["page"] == args.page and f["ids"] == [args.id] and "text" in f
                ),
                None,
            )
            if target is None:
                raise ValueError("Unknown word on the selected page")
            if args.command == "samples":
                from base64 import b64decode

                from .samples import sample_bounds
                from .source import load

                if args.source is None:
                    page = next(p for p in r["pages"] if p["page"] == args.page)
                    image = b64decode(page["image"].split(",", 1)[1], validate=True)
                    raster = load(image)[0][0].gray
                else:
                    raster = load(args.source, dpi=r["source"]["dpi"], pages=[args.page])[0][0].gray
                result = sample_bounds(
                    target["evidence"].get("comparison"),
                    page=raster,
                    repeat=(1, 1) if args.pixels else None,
                    limits=args.limits,
                )
                _json_result(result, args.output, args.report, args.source)
                return 0 if result["lower"] > 0 else 2
            if args.command == "opening":
                from .opening import opening_certificate

                try:
                    result = opening_certificate(target["evidence"].get("comparison"))
                except ValueError as exc:
                    print(f"No opening test. {exc}", file=sys.stderr)
                    return 2
                _json_result(result, args.output, args.report, args.source)
                return 0
            result = sufficient_window(
                target["evidence"].get("comparison"), tolerance=args.tolerance, diagnostics=True
            )
            if args.certificate_only and result["status"] != "certified":
                print("No certificate issued. " + result["reason"], file=sys.stderr)
                return 2
            _json_result(
                result["certificate"] if args.certificate_only else result,
                args.output,
                args.report,
                args.source,
            )
        elif args.command == "transfer":
            result = transfer_test(args.source, args.claims, args.first, args.second, dpi=args.dpi)
            _json_result(result, args.output, args.source, args.claims)
        elif args.command == "demo":
            from .webapp import example

            sample = example(args.case, validate=True)
            _write(sample, args.output or [Path("inkproof-demo.html")], [])
        elif args.command == "replay":
            data = Report.read(args.report)
            if "spotcheck" in data:
                from .spotcheck import SpotCheck

                SpotCheck(data)
            if args.refit:
                from .refit import refit

                if args.source is None:
                    raise ValueError("Provide the original source for a refit")
                result = refit(data, args.source)
            else:
                result = data.replay(args.source)
            print(json.dumps(result))
        elif args.command == "render":
            item = Report.read(args.report)
            item.replay()
            _write(item, [args.output], [args.report])
        elif args.command == "serve":
            from .webapp import example, server

            report = Report.read(args.report) if args.report else None
            if args.case:
                report = example(args.case, validate=True)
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
