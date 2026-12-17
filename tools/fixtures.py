"""Build two controlled integration cases. Never used as benchmark pages."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from inkproof import verify
from inkproof.raster import ASSETS, font

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def science():
    dest = EXAMPLES / "science"
    paper = Image.new("L", (1360, 1120), 253)
    draw = ImageDraw.Draw(paper)
    words = []

    def rule(x, y, x1, y1, width=2, fill=54):
        draw.line((x, y, x1, y1), fill=fill, width=width)

    def put(
        s,
        x,
        y,
        size=32,
        face="Tinos",
        anchor="ls",
        *,
        key=None,
        mode="region",
        claim=None,
        label=None,
    ):
        f = font(face, size)
        draw.text((x, y), s, font=f, fill=21, anchor=anchor)
        left, top, right, bottom = draw.textbbox((x, y), s, font=f, anchor=anchor)
        if key:
            item = {
                "id": key,
                "text": claim if claim is not None else s,
                "mode": mode,
                "box": [left - 5, top - 5, right + 5, bottom + 5],
                "label": label or s,
            }
            words.append(item)
        return right

    put("OPTICAL METHODS", 66, 65, 27, "Tinos-Bold")
    put("LAB RECORD    03", 1294, 65, 27, "Tinos-Bold", "rs")
    rule(66, 84, 1294, 84, 4)
    put("Spectral response", 66, 169, 72, "Tinos-Bold")
    put("Absorbance by sample", 66, 232, 37, "Tinos-Bold")
    put("Wavelength in nanometers", 1294, 232, 30, "Tinos", "rs")
    rule(66, 258, 1294, 258)
    for s, x, k in (
        ("Sample", 172, "sample"),
        ("450", 576, "lambda-450"),
        ("610", 1070, "lambda-610"),
    ):
        put(s, x, 309, 37, "Tinos-Bold", "ms", key=k, label="Column " + s)
    rule(66, 327, 1294, 327, 1)
    for i, (name, a, b) in enumerate(
        [("A1", "0.672", "0.081"), ("A2", "0.672", "0.106"), ("B1", "0.481", "0.123")]
    ):
        y = 391 + i * 80
        put(name, 172, y, 40, "Tinos", "ms", key=name, label="Row " + name)
        for x, w, light in ((576, a, "450"), (1070, b, "610")):
            put(
                w,
                x,
                y,
                40,
                "Tinos",
                "ms",
                key=name + "-" + light,
                mode="number",
                label=name + " · " + light,
            )
        rule(66, y + 23, 1294, y + 23, 1, 145)
    # The two exponent regions deliberately retain their real vertical extents.
    put("Coefficient", 66, 639, 32, "Tinos-Bold")
    put("3.84 ×", 66, 722, 50)
    end = put("10", 227, 722, 50, key="base", label="Base", mode="number")
    put("−3", end + 9, 700, 30, key="power", label="Exponent", mode="number")
    put("Offset", 575, 639, 32, "Tinos-Bold")
    put("−0.72", 575, 722, 50, key="offset", label="Offset", claim="", mode="number")
    put("Reserve", 1018, 639, 32, "Tinos-Bold")
    words.append(
        {
            "id": "invented",
            "label": "Reserve",
            "box": [1018, 677, 1145, 731],
            "text": "299",
            "mode": "number",
        }
    )
    rule(66, 767, 1294, 767, 2)
    put("Instrument connections", 66, 828, 37, "Tinos-Bold")
    coords = [(68, 873, 340, 977), (537, 873, 809, 977), (1006, 873, 1278, 977)]
    for i, (key, label) in enumerate(
        [("source", "Source"), ("filter", "Filter"), ("sensor", "Sensor")]
    ):
        box = coords[i]
        draw.rectangle(box, width=3, outline=24)
        put(label, (box[0] + box[2]) // 2, 939, 39, "Tinos", "ms")
        words.append({"id": key, "text": label, "label": label, "box": list(box), "mode": "region"})
    rule(340, 925, 537, 925, 4, 20)
    rule(66, 1021, 1294, 1021, 2)
    put("Controlled example for checking layout and field assignments", 66, 1073, 28)
    put("1 / 1", 1294, 1073, 28, "Tinos", "rs")
    relations = [
        {"kind": "cell", "ids": ["A2-450", "A1", "lambda-450"]},
        {"kind": "cell", "ids": ["A1-450", "A1", "lambda-450"]},
        {"kind": "order", "ids": ["lambda-610", "lambda-450"], "axis": "x"},
        {"kind": "script", "ids": ["base", "power"], "position": "baseline"},
        {"kind": "field", "ids": ["A1-610"], "value": "0.81"},
        {"kind": "link", "ids": ["source", "filter"]},
        {"kind": "link", "ids": ["filter", "sensor"]},
    ]
    claims = {"size": list(paper.size), "words": words, "relations": relations}
    paper.save(dest / "record.png")
    (dest / "claims.json").write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")
    record = verify(dest / "record.png", claims, title="Spectral response")
    print("science", record["summary"], flush=True)
    for item in record.findings:
        if item["status"] != "supported" and item["kind"] != "region" or item["kind"] == "link":
            print(item["kind"], item["ids"], item["status"], item["reason"], flush=True)
    record.replay(dest / "record.png")
    record.save(ROOT / "docs" / "science.html")


def hidden_pdf():
    """Reuse the exact captured OCR output as untrusted invisible PDF text."""
    dest = EXAMPLES / "text-layer" / "worksheet.pdf"
    image = ASSETS.parent / "demo" / "relay.png"
    words = json.loads((image.parent / "claims.json").read_text())["words"]
    with Image.open(image) as im:
        width, height = im.size
    factor = 72 / 144
    pdfmetrics.registerFont(TTFont("Tinos", str(ASSETS / "Tinos.ttf")))
    pdf = canvas.Canvas(str(dest), pagesize=(width * factor, height * factor), invariant=1)
    pdf.setTitle("Controlled worksheet with a captured OCR layer")
    pdf.setAuthor("InkProof contributors")
    pdf.drawImage(ImageReader(str(image)), 0, 0, width=width * factor, height=height * factor)
    for word in words:
        x, y, r, b = word["box"]
        s = word["text"]
        size = 35.3 * factor
        # Right align like the original. The PDF reader still has to locate
        # actual ink, including the point beyond the text layer's first digit.
        run = pdf.beginText(
            (r - 6) * factor - pdfmetrics.stringWidth(s, "Tinos", size), (height - b + 6.4) * factor
        )
        run.setTextRenderMode(3)
        run.setFont("Tinos", size)
        run.textOut(s)
        pdf.drawText(run)
    pdf.save()
    for dpi in (144, 180, 288):
        report = verify(dest, dpi=dpi)
        report.replay(dest)
        print("PDF", dpi, report["summary"], flush=True)
        for item in report.findings:
            if item["status"] == "flag" or item.get("text") == "147":
                print(
                    item["text"],
                    item["status"],
                    item["box"],
                    item["evidence"].get("proposal"),
                    flush=True,
                )


if __name__ == "__main__":
    science()
    hidden_pdf()
