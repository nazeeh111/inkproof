"""Standalone HTML reports and a loopback-only upload service."""

from __future__ import annotations

import base64
import hashlib
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .audit import audit
from .claims import parse_claims
from .engine import verify
from .report import Report, canonical

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
MAX_REQUEST = 48 * 1024 * 1024


def demo():
    """Re-score actual captured predictions. Extractor scores are display-only."""
    directory = ROOT / "demo"
    page = directory / "relay.png"
    data = json.loads((directory / "claims.json").read_text())
    for word in data["words"]:
        i, j = int(word["id"][1]) - 1, int(word["id"][3]) - 1
        word["label"] = f"{'AB'[i // 4]}{1 + i % 4} · {('Rise time', 'Delay', 'Fall time')[j]}"
    report = verify(page, data, title="Relay calibration")
    engines = []
    for tag, name in (("ppocr", "PP-OCRv6"), ("tesseract", "Tesseract")):
        raw = json.loads((directory / f"{tag}.jsonl").read_text())
        if raw["sha256"] != report["source"]["sha256"]:
            raise ValueError("Demo capture is stale")
        predictions = {s["id"]: {"text": s["text"], "score": s["confidence"]} for s in raw["words"]}
        engines.append({"name": name, "version": raw["version"], "predictions": predictions})
    report["example"] = {
        "kind": "Selected synthetic stress case",
        "engines": engines,
        "target": "r3c2",
        "control": "r5c2",
    }
    vision = json.loads((directory / "relay-vision.json").read_bytes())
    if vision["sha256"] != report["source"]["sha256"]:
        raise ValueError("Supplemental OCR capture is stale")
    report["example"]["later_reader"] = {
        "name": "Apple Vision",
        "version": vision["version"],
        "predictions": {
            s["id"]: {"text": s["text"], "score": s["confidence"]} for s in vision["words"]
        },
    }
    from .ranking import rank_numeric

    field = next(t for t in data["words"] if t["id"] == "r3c2")
    report["example"]["ranking"] = rank_numeric(page, field["box"], ["147", ".147", "1.47", "14.7"])
    record = directory / "intervention.json"
    if record.is_file():
        history = json.loads(record.read_text())
        if (
            history["source_sha256"] == report["source"]["sha256"]
            and history["claims_sha256"] == report["pages"][0]["claims_sha256"]
        ):
            report["example"]["intervention"] = history
    return report


EXAMPLES = ("relay", "aberdeen", "wells", "birr")


def example(name, *, validate=False):
    """Build a shipped example from its own registered input and recorded claims."""
    if name == "relay":
        return demo()
    if name in ("aberdeen", "birr"):
        from .archive import archive_demo

        return archive_demo(validate=validate, birr=name == "birr")
    if name == "wells":
        from .wells import wells_demo

        return wells_demo(validate=validate)
    raise ValueError("Unknown example")


def _embed(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def html(report: Report, *, live=False):
    """No external fonts or scripts. Data scope is confined to the JSON node."""
    if any("image" not in p for p in report["pages"]):
        raise ValueError("A visual report needs embedded page images")
    script = "\n".join(
        (WEB / file).read_text(encoding="utf8")
        for file in (
            "window.js",
            "forecast.js",
            "wells.js",
            "birr.js",
            "rank.js",
            "position_engine.js",
            "first_stroke.js",
            "twin_cases.js",
            "twins.js",
            "point_examples.js",
            "aperture_cases.js",
            "aperture.js",
            "aperture_panel.js",
            "point_test.js",
            "spotcheck.js",
            "review.js",
            "challenges.js",
            "app.js",
        )
    )
    css = (WEB / "app.css").read_text(encoding="utf8")
    for name in ("IBMPlexSans", "IBMPlexMono"):
        css = css.replace("@" + name + "@", _embed(ROOT / "assets" / (name + ".ttf")))
    code_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    payload = (
        canonical(report)
        .decode()
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    template = (WEB / "index.html").read_text(encoding="utf8")
    terms = "\n".join(
        (ROOT / "assets" / (name + ".OFL.txt")).read_text(encoding="utf8")
        for name in ("IBMPlexSans", "IBMPlexMono")
    )
    template = template.replace("@FONTLICENSE@", terms.replace("<", "&lt;"))
    connection = "'self'" if live else "'none'"
    return (
        template.replace("@CONNECT@", connection)
        .replace("@DIGEST@", code_hash)
        .replace("@LIVE@", "true" if live else "false")
        .replace("@CSS@", css)
        .replace("@JS@", script)
        .replace("@REPORT@", payload)
    )


def _api(request):
    if not isinstance(request, dict) or not isinstance(request.get("source"), str):
        raise ValueError("Expected a base64 source and optional claims")
    raw = base64.b64decode(request["source"], validate=True)
    claims = request.get("claims")
    if isinstance(claims, str):
        claims = parse_claims(claims, request.get("format", "auto"))
    if request.get("profile", "visual") not in ("visual", "table", "guarded"):
        raise ValueError("Use the visual, table or guarded profile")
    for key in ("share_typography", "check_edges", "adapt", "coverage"):
        if request.get(key) is not None and type(request[key]) is not bool:
            raise ValueError(key + " must be true or false")
    from .guard import verify_guarded

    check = {"visual": verify, "table": audit, "guarded": verify_guarded}[
        request.get("profile", "visual")
    ]
    return check(
        raw,
        claims,
        dpi=request.get("dpi", 180),
        pages=request.get("pages"),
        coverage=request.get("coverage"),
        title=request.get("title", "Document"),
        share_typography=request.get("share_typography") is True,
        check_edges=request.get("check_edges") is not False,
        adapt=request.get("adapt") is not False,
    )


def _rank_api(request):
    """A local upload only. Never interpret a string in a request as a disk path."""
    from .ranking import rank_numeric

    if (
        not isinstance(request, dict)
        or set(request)
        - {"source", "box", "readings", "context_boxes", "page", "dpi", "detail", "adapt"}
        or not isinstance(request.get("source"), str)
    ):
        raise ValueError("Supply the page, field box and numerical readings")
    opts = request.copy()
    raw = base64.b64decode(opts.pop("source"), validate=True)
    if not {"box", "readings"} <= opts.keys():
        raise ValueError("Supply a field box and at least two literal readings")
    return rank_numeric(raw, **opts)


def _position_api(request, *, script=False):
    from .inspection import inspect_point, inspect_script

    keys = {"source", "page", "dpi", "levels", "budget"}
    keys.update({"base", "operand"} if script else {"box", "digits", "pale", "style", "drift"})
    mandatory = {"base", "operand"} if script else {"box", "digits"}
    if (
        not isinstance(request, dict)
        or set(request) - keys
        or not mandatory <= request.keys()
        or not isinstance(request.get("source"), str)
    ):
        raise ValueError("Supply a base64 source and the required field coordinates")
    opts = request.copy()
    raw = base64.b64decode(opts.pop("source"), validate=True)
    if not raw:
        raise ValueError("Empty source")
    return (inspect_script if script else inspect_point)(raw, **opts)


def _evidence_api(request):
    from .evidence import inspect_evidence

    if (
        not isinstance(request, dict)
        or not isinstance(request.get("source"), str)
        or set(request)
        - {
            "source",
            "kind",
            "box",
            "page",
            "dpi",
            "budget",
            "levels",
            "pale",
            "style",
            "body",
            "digits",
            "runs",
            "rim",
        }
    ):
        raise ValueError("Supply a base64 source and evidence settings")
    opts = request.copy()
    raw = base64.b64decode(opts.pop("source"), validate=True)
    if not raw:
        raise ValueError("Empty source")
    return inspect_evidence(raw, **opts)


def server(port=8765, initial=None):
    """Construct a single-user local HTTP server. No path-to-file endpoint."""
    initial = initial if initial is not None else demo()

    class App(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def answer(self, code, data, mime="application/json"):
            if not isinstance(data, bytes):
                data = canonical(data)
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin")
            return host in (
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            ) and origin in (None, f"http://{host}")

        def do_GET(self):
            if not self.allowed():
                return self.answer(403, {"error": "Loopback clients only"})
            if self.path == "/":
                return self.answer(200, html(initial, live=True).encode(), "text/html")
            if self.path in {"/api/examples/" + name for name in EXAMPLES}:
                try:
                    report = example(self.path.rsplit("/", 1)[1], validate=True)
                except Exception:
                    return self.answer(422, {"error": "Could not reproduce this example."})
                return self.answer(200, report)
            if self.path == "/api/health":
                return self.answer(200, {"version": initial["version"]})
            return self.answer(404, {"error": "Unknown route"})

        def do_POST(self):
            if not self.allowed() or self.headers.get("X-InkProof") != "1":
                return self.answer(
                    403, {"error": "Expected a same-origin request with X-InkProof: 1"}
                )
            if self.path not in (
                "/api/verify",
                "/api/rank",
                "/api/evidence",
                "/api/positions",
                "/api/script",
            ):
                return self.answer(404, {"error": "Unknown route"})
            if self.headers.get_content_type() != "application/json":
                return self.answer(415, {"error": "Send JSON"})
            self.connection.settimeout(30)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= MAX_REQUEST:
                    return self.answer(413, {"error": "Request exceeds 48 MiB"})
                payload = self.rfile.read(n)
                request = json.loads(payload)
                if self.path == "/api/evidence":
                    result = _evidence_api(request)
                elif self.path in ("/api/positions", "/api/script"):
                    result = _position_api(request, script=self.path == "/api/script")
                else:
                    result = (_rank_api if self.path == "/api/rank" else _api)(request)
                body = canonical(result)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                return self.answer(400, {"error": str(exc)[:280]})
            except Exception:
                return self.answer(
                    422, {"error": "Could not read the page. Try an unlocked PDF or a PNG image."}
                )
            self.answer(200, body)

    return HTTPServer(("127.0.0.1", port), App)
