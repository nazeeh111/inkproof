"""Use real historical pixels. Neither the roster nor the prediction includes a transcript."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof import audit, predict_mark, refit, sufficient_window, verify
from inkproof.archive import FOLDER, NAME, TARGET, archive_demo
from inkproof.cli import main
from inkproof.webapp import _api
from tools.check_window import check

DEMO = Path(__file__).resolve().parents[1] / "examples/aberdeen"
FILE = FOLDER / (NAME + ".png")
BOXES = json.loads((DEMO / "boxes.json").read_bytes())


def test_covered_word_invariance_and_quarantine():
    raw = np.array(Image.open(FILE).convert("L"))
    x, y, r, b = BOXES[TARGET]
    stamp = predict_mark(raw, BOXES, TARGET)
    assert stamp["status"] == "predicted"
    assert stamp["digit_count"] == 4 and stamp["after_digits"] == 3
    assert len(stamp["row"]) >= 6 and len(stamp["column"]) >= 6
    all_donors = stamp["row"] + stamp["column"]
    assert len({k["patch_sha256"] for k in all_donors}) == len(all_donors)
    for m in all_donors:
        x0, t, u, d = m["field"]
        assert x0 >= r or u <= x or t >= b or d <= y
    hidden = raw.copy()
    rng = np.random.default_rng(666)
    for pixels in (0, 127, 255, rng.integers(0, 256, (b - y, r - x), dtype=np.uint8)):
        hidden[y:b, x:r] = pixels
        # An overlapping field carrying a different ID may never become a donor.
        altered = dict(reversed(list(BOXES.items())))
        altered.update(leak=[x - 1, y, r, b])
        assert predict_mark(hidden, altered, TARGET) == stamp
    one = {TARGET: BOXES[TARGET]}
    assert predict_mark(raw, one, TARGET)["status"] == "abstain"
    with pytest.raises(ValueError):
        predict_mark(raw, one, "missing")
    with pytest.raises(ValueError):
        predict_mark(raw, {**one, "bad": [0, 0, 0, 0]}, TARGET)


def test_real_case_and_refit(tmp_path):
    report = archive_demo(validate=True)
    f = next(i for i in report.findings if i["ids"] == [TARGET])
    cmp = f["evidence"]["comparison"]
    assert cmp["labels"] == ["028-0", "028·0"] and f["suggestion"] is None
    assert f["kind"] == "point" and f["status"] == "flag"
    assert cmp["models"]["fit"] == "withheld cell"
    assert cmp["stable"] and cmp["preference"] == 1
    assert check(sufficient_window(cmp)["certificate"])["preference"] == 1
    assert refit(report, FILE)["observations"] == 178
    assert (
        main(
            [
                "forecast",
                str(FILE),
                str(DEMO / "boxes.json"),
                TARGET,
                "-o",
                str(tmp_path / "p.json"),
            ]
        )
        == 0
    )
    output = json.loads((tmp_path / "p.json").read_bytes())
    output.pop("masked_page_sha256")
    assert output == f["evidence"]["forecast"]
    # Same claim, explicit frozen profile. This is a development example for audit().
    old = verify(FILE, report.transcription(), check_edges=False)
    assert next(i for i in old.findings if i["ids"] == [TARGET])["status"] == "abstain"
    assert "profile" not in old["settings"]


def test_scope_and_no_unearned_support(tmp_path):
    src = FOLDER / "relay.png"
    claims = json.loads((FOLDER / "claims.json").read_text())
    claims["words"][0]["mode"] = "region"
    report = audit(src, claims, points="off", replicated=False, embed=False, detail=False)
    assert all(i["status"] == "abstain" for i in report.findings if i["kind"] == "region")
    assert refit(report, src)["refitted"]
    assert report.replay(src)["witnesses"] == 0
    with pytest.raises(ValueError):
        audit(src, claims, points="invalid")
    with pytest.raises(ValueError):
        _api({"profile": "invalid", "source": "YWJj"})
    with pytest.raises(ValueError):
        _api({"adapt": "yes", "source": "YWJj"})
    out = tmp_path / "v2.json"
    assert main(["verify", str(src), str(FOLDER / "claims.json"), "--table", "-o", str(out)]) == 0
    assert json.loads(out.read_text())["settings"]["profile"] == "table/1"
