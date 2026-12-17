"""Exercise public commands, the independent replay and tamper detection."""

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from inkproof import Report, refit, verify
from inkproof.cli import main
from inkproof.raster import ASSETS, font
from tools.check_window import check


def test_pair_window_and_refit(tmp_path):
    p = tmp_path / "page.png"
    x = Image.new("L", (145, 50), 255)
    ImageDraw.Draw(x).text((8, 2), "217.3", font=font("Tinos", 42), fill=15)
    x.save(p)
    r = verify(p, [{"id": "k", "text": "2173", "box": [0, 0, 145, 50]}])
    path = tmp_path / "review.json"
    r.review(1, "k", "217.3")
    r.save(path)
    r = Report.read(path)
    assert refit(r, p)["refitted"]
    assert main(["replay", str(path), "--source", str(p), "--refit"]) == 0
    assert main(["replay", str(path), "--refit"]) == 1
    assert main(["window", str(path), "bad-key"]) == 1
    proof = tmp_path / "proof.json"
    args = ["window", str(path), "k", "--source", str(p), "--certificate-only"]
    assert main([*args, "--tolerance", "255", "-o", str(proof)]) == 2
    assert not proof.exists()
    assert main([*args, "-o", str(proof)]) == 0
    assert check(json.loads(proof.read_text()))["minimum_gap"] > 0
    assert main([*args, "-o", str(path)]) == 1
    duel = tmp_path / "pair.json"
    assert (
        main(["duel", str(p), "2173", "217.3", "--box", "0", "0", "145", "50", "-o", str(duel)])
        == 0
    )
    data = json.loads(duel.read_text())
    assert data["labels"] == ["2173", "217.3"] and data["preference"] == 1
    assert main(["duel", str(p), "X", "217.3", "--box", "0", "0", "145", "50"]) == 1
    r.findings[0]["reason"] = "A different claim about the source."
    assert r.replay(p)["external_source"]
    with pytest.raises(ValueError, match="Findings differ"):
        refit(r, p)


def test_transfer_command(tmp_path):
    path = ASSETS.parent / "demo"
    out = tmp_path / "transfer.json"
    args = [
        "transfer",
        str(path / "relay.png"),
        str(path / "claims.json"),
        "r3c2",
        "r5c2",
        "-o",
        str(out),
    ]
    assert main(args) == 0
    assert json.loads(out.read_text())["different_pixels"] == 46


def test_pdf_refit_rereads_hidden_layer():
    p = Path(__file__).resolve().parents[1] / "examples/text-layer/worksheet.pdf"
    report = verify(p, detail=False, embed=False)
    assert refit(report, p)["pdf_layer_reextracted"]


def test_refit_embedded_pdf_retains_coverage():
    source = Path(__file__).resolve().parents[1] / "examples/text-layer/worksheet.pdf"
    report = verify(source, coverage=True, detail=False, embed=False)
    assert report["summary"]["observations"] > report["summary"]["fields"]
    receipt = refit(report, source)
    assert receipt["pdf_layer_reextracted"]
    assert receipt["observations"] == report["summary"]["observations"]
