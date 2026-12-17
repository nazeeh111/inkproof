"""Check scale changes across ALTO page units, source pixels and a IIIF Canvas."""

import json

import pytest
from PIL import Image, ImageDraw, ImageFont

from examples.iiif_review import comments
from inkproof import Report, verify
from inkproof.claims import from_alto

CANVAS = "https://example.org/canvas/7"
NOTES = "https://example.org/reviews/7/revision-1"
ALTO = """<alto xmlns="http://www.loc.gov/standards/alto/ns-v3#">
<Description><MeasurementUnit>inch1200</MeasurementUnit></Description>
<Layout><Page ID="p" WIDTH="1200" HEIGHT="720"><PrintSpace><TextBlock><TextLine>
<String ID="v" CONTENT="07.60" HPOS="85" VPOS="165" WIDTH="146" HEIGHT="73"/>
<String ID="w" CONTENT="08.80" HPOS="1160" VPOS="640" WIDTH="40" HEIGHT="80"/>
</TextLine></TextBlock></PrintSpace></Page></Layout></alto>"""


def test_alto_to_canvas():
    # Deliberately blank image. The submitted numbers should trigger blank-region flags.
    page = Image.new("L", (300, 180), 255)
    report = verify(page, from_alto(ALTO), check_edges=False)
    assert [w["box"] for w in report["pages"][0]["words"]] == [
        [21, 41, 58, 60],
        [290, 160, 300, 180],
    ]
    report.review(1, "v", "08.10")
    result = comments(report, page, 1, CANVAS, (200, 120), NOTES)
    assert result["id"] == NOTES
    assert result["type"] == "AnnotationPage"
    assert len({a["id"] for a in result["items"]}) == 2
    targets = [a["target"] for a in result["items"]]
    assert all(t["source"] == CANVAS for t in targets)
    assert [t["selector"]["value"] for t in targets] == ["xywh=14,27,25,13", "xywh=193,106,7,14"]
    assert all(a["motivation"] == "commenting" for a in result["items"])
    assert all(t not in json.dumps(result) for t in ["07.60", "08.80", "08.10", "base64"])
    with pytest.raises(ValueError, match="full-page"):
        comments(report, page, 1, CANVAS, (120, 200), NOTES)
    with pytest.raises(ValueError, match="page number"):
        comments(report, page, 2, CANVAS, (200, 120), NOTES)
    with pytest.raises(ValueError, match="identifier"):
        comments(report, page, 1, "#xywh=0,0,4,4", (200, 120), NOTES)
    page.putpixel((3, 1), 128)
    with pytest.raises(ValueError, match="digest"):
        comments(report, page, 1, CANVAS, (200, 120), NOTES)


def test_private_review_with_real_rasters(tmp_path):
    page = Image.new("L", (320, 160), 255)
    ImageDraw.Draw(page).text((22, 21), "10.50", font=ImageFont.load_default(size=56), fill=5)
    png = tmp_path / "scan.png"
    page.save(png)
    claims = [
        {"id": "figure", "text": "10.50", "box": [16, 14, 225, 92], "mode": "number"},
        {"id": "wrong", "text": "200", "box": [16, 94, 225, 152]},
        {"id": "anchor", "text": "table", "box": [244, 110, 292, 141], "mode": "region"},
    ]
    report = verify(png, claims, check_edges=False)
    location = report.save(tmp_path / "review.json")
    readback = Report.read(location)
    before = location.read_bytes()
    result = comments(readback, png, 1, CANVAS, (320, 160), NOTES)
    assert location.read_bytes() == before
    flags = [item for item in report.findings if item["status"] == "flag"]
    assert len(result["items"]) == len(flags)
    assert all(item["body"]["type"] == "TextualBody" for item in result["items"])
    assert any(
        item["target"]["selector"]["value"] == "xywh=16,94,209,58" for item in result["items"]
    )
    assert all(
        item["target"]["selector"]["value"] != "xywh=244,110,48,31" for item in result["items"]
    )
    with pytest.raises(ValueError, match="separate"):
        comments(report, png, 1, CANVAS, (320, 160), CANVAS)
    with pytest.raises(ValueError, match="dimensions"):
        comments(report, png, 1, CANVAS, (320.0, 160), NOTES)
