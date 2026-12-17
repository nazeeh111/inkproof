"""Exercise upload boundaries without a network, then the real HTTP path."""

import base64
import hashlib
import http.client
import io
import json
import os
import threading
from contextlib import closing

import pytest
from PIL import Image, ImageDraw

from inkproof import Report, verify
from inkproof.cli import main
from inkproof.raster import font
from inkproof.webapp import _api, html, server


def example():
    im = Image.new("L", (145, 60), 255)
    ImageDraw.Draw(im).text((8, 6), "217.3", font=font("Tinos", 42), fill=15)
    out = io.BytesIO()
    im.save(out, "PNG")
    claims = [{"box": [0, 0, *im.size], "text": "217.3", "id": "<script>alert(0)</script>"}]
    return out.getvalue(), claims


def test_report_content_policy_and_untrusted_text():
    image, claims = example()
    title = "</script><script>window.name=1</script>"
    r = _api(dict(source=base64.b64encode(image).decode(), title=title, claims=json.dumps(claims)))
    assert r["title"] == title
    output = html(r)
    assert title not in output and claims[0]["id"] not in output
    assert "connect-src 'none'" in output and "SIL OPEN FONT LICENSE" in output
    script = output.split("<script>")[-1].split("</script>")[0]
    codehash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert ("'sha256-" + codehash + "'") in output
    assert "connect-src 'self'" in html(r, live=True)
    assert r.replay(image)["witnesses"] == 1
    with pytest.raises(ValueError):
        _api({"source": "not base64."})


def test_pdf_extraction_and_selecting_pages():
    from reportlab.pdfgen import canvas

    file = io.BytesIO()
    c = canvas.Canvas(file, pagesize=(400, 200))
    c.setFont("Times-Roman", 23)
    c.drawString(50, 140, "Claim 182.4")
    c.showPage()
    c.setFont("Helvetica", 19)
    c.drawString(25, 90, "92.31")
    c.save()
    pdf = file.getvalue()
    r = verify(pdf)
    assert len(r["pages"]) == 2
    assert [[w["text"] for w in p["words"]] for p in r["pages"]] == [["Claim", "182.4"], ["92.31"]]
    assert r.replay(pdf)["witnesses"] >= 2
    p2 = verify(pdf, pages=[2])
    assert p2["pages"][0]["page"] == 2 and p2.replay(pdf)["pages"] == 1
    with pytest.raises(ValueError):
        verify(pdf, pages=[0])


def test_cli_roundtrip(tmp_path):
    im, claims = example()
    src = tmp_path / "page.png"
    src.write_bytes(im)
    manifest = tmp_path / "fields.json"
    manifest.write_text(json.dumps(claims))
    result = tmp_path / "report.json"
    interactive = tmp_path / "report.html"
    assert main(["verify", str(src), str(manifest), "-o", str(result), "-o", str(interactive)]) == 0
    assert main(["replay", str(result), "--source", str(src)]) == 0
    assert Report.read(result).html() == interactive.read_text()
    assert main(["verify", str(src), str(manifest), "-o", str(manifest)]) == 1
    assert json.loads(manifest.read_text()) == claims
    assert main(["render", str(result), "-o", str(interactive)]) == 0
    assert main(["verify", str(src)]) == 1


def test_service_on_loopback():
    raw, claims = example()
    r = verify(raw, claims)
    try:
        app = server(0, r)
    except PermissionError:
        if os.environ.get("GITHUB_ACTIONS"):
            raise
        pytest.skip("Loopback sockets are unavailable in this sandbox. Required in CI.")
    thread = threading.Thread(target=app.serve_forever, daemon=True)
    thread.start()
    try:

        def request(route, payload=None, headers=None):
            with closing(
                http.client.HTTPConnection("127.0.0.1", app.server_port, timeout=30)
            ) as conn:
                conn.request("POST" if payload else "GET", route, payload, headers or {})
                res = conn.getresponse()
                return res.status, res.read()

        assert request("/api/health")[0] == 200
        assert request("/api/health", headers={"Host": "unrelated.example"})[0] == 403
        assert request("/")[0] == 200
        assert request("/not-a-file")[0] == 404
        assert request("/api/examples/unknown")[0] == 404
        assert request("/api/examples/relay", headers={"Host": "unrelated.example"})[0] == 403
        example_status, example_body = request("/api/examples/relay")
        assert example_status == 200
        assert Report(json.loads(example_body)).replay()["witnesses"] > 0
        data = json.dumps({"claims": claims, "source": base64.b64encode(raw).decode()})
        opt = {"Content-Type": "application/json", "X-InkProof": "1"}
        assert request("/api/verify", data)[0] == 403
        assert (
            request("/api/verify", data, {**opt, "Origin": "https://unrelated.example"})[0] == 403
        )
        status, body = request("/api/verify", data, opt)
        assert status == 200
        assert Report(json.loads(body)).replay(raw)["witnesses"] == 1
        assert request("/api/verify", "{}", opt)[0] == 400
        assert request("/api/rank", "{}", opt)[0] == 400
        assert request("/api/rank", data)[0] == 403
        item = json.loads(body)["pages"][0]["words"][0]
        rank_request = {
            "source": json.loads(data)["source"],
            "box": item["box"],
            "readings": ["34", "3.4", "3·4"],
        }
        status, out = request("/api/rank", json.dumps(rank_request), opt)
        assert status == 200 and json.loads(out)["schema"] == "inkproof.rank/1"
    finally:
        app.shutdown()
        thread.join(timeout=2)
        app.server_close()
