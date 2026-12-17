"""End-to-end checks for the two small examples in the repository."""

from pathlib import Path

import pytest

from inkproof import verify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_spectral_response():
    source = EXAMPLES / "science" / "record.png"
    report = verify(source, source.with_name("claims.json"))
    report.replay(source)
    flags = [(i["kind"], i["ids"][0]) for i in report.findings if i["status"] == "flag"]
    assert sorted(flags) == sorted(
        [
            ("cell", "A2-450"),
            ("link", "filter"),
            ("order", "lambda-610"),
            ("script", "base"),
            ("field", "A1-610"),
            ("blank", "invented"),
            ("omission", "offset"),
        ]
    )
    for kind, first in (("cell", "A1-450"), ("link", "source")):
        assert any(
            item["ids"][0] == first and item["kind"] == kind and item["status"] == "supported"
            for item in report.findings
        )
    assert report["summary"]["abstain"] == 9


@pytest.mark.parametrize("dpi", [144, 180, 288])
def test_invisible_ocr_versus_visible_pdf(dpi):
    path = EXAMPLES / "text-layer" / "worksheet.pdf"
    report = verify(path, dpi=dpi)
    report.replay(path)
    assert report["summary"]["fields"] == 24
    twins = sorted(
        (f for f in report.findings if f.get("text") == "147"), key=lambda f: f["box"][1]
    )
    assert [f["status"] for f in twins] == ["flag", "supported"]
    assert twins[0]["evidence"]["proposal"] == ".147"
    assert twins[0]["box"][0] < twins[0]["input_box"][0]
    assert report["summary"]["flag"] == 1
