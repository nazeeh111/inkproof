import numpy as np
import pytest
from PIL import Image, ImageDraw

from inkproof import Report, verify
from inkproof.claims import from_alto, from_tsv
from inkproof.raster import ASSETS, font
from inkproof.webapp import demo

RELAY = ASSETS.parent / "demo" / "relay.png"


def crop(text, face="Arimo"):
    f = font(face, 46)
    x0, y0, x1, y1 = f.getbbox(text)
    im = Image.new("L", (x1 - x0 + 20, y1 - y0 + 20), 255)
    ImageDraw.Draw(im).text((10 - x0, 10 - y0), text, fill=14, font=f)
    return im


def check(im, text, **opts):
    return verify(im, [{"id": "k", "box": [0, 0, *im.size], "text": text, **opts}])


def by_id(r, key):
    return next(i for i in r.findings if i["ids"] == [key])


def test_consensus_control_pair_and_intervention():
    report = demo()
    assert report["summary"] == dict(fields=24, observations=24, flag=1, abstain=0, supported=23)
    assert report.replay(RELAY)["witnesses"] == 24
    suspect = by_id(report, "r3c2")
    assert suspect["status"] == "flag" and suspect["suggestion"] is None
    assert suspect["evidence"]["proposal"] == ".147"
    assert by_id(report, "r5c2")["status"] == "supported"
    for e in report["example"]["engines"]:
        assert all(
            e["predictions"][i]["text"] == "147" and e["predictions"][i]["score"] >= 0.9
            for i in ("r3c2", "r5c2")
        )
    # Swap just the two disputed crops. The finding should follow the pixels.
    with Image.open(RELAY) as im:
        gray = np.array(im)
    a, b = gray[465:501, 730:806].copy(), gray[593:629, 730:806].copy()
    assert np.sum(a != b) == 46
    gray[465:501, 730:806], gray[593:629, 730:806] = b, a
    swapped = verify(gray, report.transcription())
    assert by_id(swapped, "r5c2")["status"] == "flag"
    assert by_id(swapped, "r3c2")["status"] == "supported"


def test_tight_boxes():
    tsv = "level\tpage_num\tleft\ttop\twidth\theight\ttext\n5\t1\t749\t471\t50\t24\t147\n5\t1\t749\t599\t50\t24\t147\n"
    claims = from_tsv(tsv)
    inside = verify(RELAY, claims, check_edges=False)
    assert inside["summary"]["flag"] == 0
    outside = verify(RELAY, claims)
    assert outside["summary"]["flag"] == 1
    item = by_id(outside, "tsv-1")
    assert item["input_box"] == [749, 471, 799, 495] and item["box"][0] < 740
    assert item["suggestion"] is None
    assert outside.replay(RELAY)["witnesses"] == 2
    assert outside.transcription()["pages"][0]["words"][0]["box"] == [749, 471, 799, 495]
    claims["pages"][0]["words"].append(
        {"box": [729, 470, 748, 497], "text": "neighbor", "mode": "region"}
    )
    assert "input_box" not in by_id(verify(RELAY, claims), "tsv-1")


def test_review_history(tmp_path):
    r = check(crop("18.45"), "18.45")
    r.review(1, "k", "19.45")
    r.undo()
    assert r.transcription()["pages"][0]["words"][0]["text"] == "18.45"
    r.redo()
    r.review(1, "k")
    assert len(r["reviews"]) == 4
    r.undo()
    assert r.transcription()["pages"][0]["words"][0]["text"] == "19.45"
    r.review(1, "k", "x")
    with pytest.raises(ValueError):
        r.redo()
    assert r.findings[0]["text"] == "18.45"
    result = Report.read(r.save(tmp_path / "test.json"))
    assert result == r
    result.replay()
    with pytest.raises(ValueError):
        r.review(2, "k", "edit")
    result["pages"][0]["words"][0]["text"] = "replaced"
    with pytest.raises(ValueError, match="digest"):
        result.replay()


def test_alternatives_and_encoding_abstention():
    im = crop("81.25")
    item = check(im, "31.25", alternatives=["81.25", "61.25"]).findings[0]
    assert item["status"] == "flag"
    assert item["evidence"]["ranking"][0]["text"] == "81.25"
    r = verify(im, "81.25")
    assert r["pages"][0]["localization"] == "estimated"
    w = check(crop("Total"), "Total", alternatives=["Tοtal"]).findings[0]  # Greek omicron
    assert w["status"] == "abstain"
    assert check(crop("5"), "五").findings[0]["status"] == "abstain"


def test_untrusted_claim_variants():
    im = crop("8")
    for bad in (
        [],
        [-10, 0, 10, 10],
        [0, 0, 100000, 1],
        ["x", 1, 2, 3],
        [False, 0, 2, 3],
        [0, 0, float("nan"), 3],
    ):
        with pytest.raises(ValueError):
            verify(im, [{"box": bad, "text": "8"}])
    with pytest.raises(ValueError):
        verify(im, [{"id": "k", "box": [0, 0, 3, 3], "text": "8"}] * 2)
    with pytest.raises(ValueError):
        verify(im, None)
    with pytest.raises(ValueError):
        verify(im, "8\f7")
    assert check(Image.new("L", (28, 25), 255), "4").findings[0]["kind"] == "blank"
    assert check(im, "").findings[0]["kind"] == "omission"
    assert check(Image.new("L", (50, 50), 120), "42").findings[0]["status"] == "abstain"
    small = check(crop("51").resize((7, 5)), "91").findings[0]
    assert small["status"] == "abstain"


def test_alto_units_and_entities():
    im = crop("4")
    xml = '<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Page WIDTH="100" HEIGHT="100"><String ID="k" CONTENT="4" HPOS="0" VPOS="0" WIDTH="100" HEIGHT="100"/></Page></alto>'
    r = verify(im, from_alto(xml))
    assert r["pages"][0]["words"][0]["box"] == [0, 0, *im.size]
    with pytest.raises(ValueError):
        from_alto("<!DOCTYPE html><alto/>")
