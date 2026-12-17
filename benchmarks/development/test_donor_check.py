"""Check the evidence path with controlled, explicit provisional labels."""

import numpy as np
import pytest

from inkproof.atlas import Field, Reading
from inkproof.raster import stretch, typeset
from inkproof.segments import PH, PW, Mark, Strip
from inkproof.witness import replay

try:
    from inkproof import donor_check
except ImportError:
    import donor_check


def setup_page(monkeypatch):
    bank = np.stack([stretch(typeset(str(d), "Tinos"), PW, PH) for d in range(10)])
    observed = (8, 6, 6, 6, 8, 8, 8)
    page = np.full((PH + 4, len(observed) * (PW + 4)), 255, np.uint8)
    fields = []
    for i, actual in enumerate(observed):
        x = i * (PW + 4) + 2
        patch = bank[actual]
        page[2 : PH + 2, x : x + PW] = np.uint8(np.rint(255 * (1 - patch)))
        mark = Mark((0, 0, PW, PH), patch, PW / PH, PH, "digit")
        strip = Strip(patch, 255, 0, [mark], PH)
        fields.append(Field(1, str(i), (x, 2, x + PW, PH + 2), strip, fold=int(i != 0)))
        generic = np.full(10, 0.25)
        generic[actual] = 0.02
        initial = generic.copy()
        if i == 0:
            initial[6] = 0.01
        fields[-1].readings[0] = Reading(
            initial, generic, bank, ["Tinos"] * 10, np.array([actual]), {}, actual, True
        )

    def reverse(costs, samples, aspects, heights):
        repaired = costs.copy()
        repaired[0, 6] = 0.03
        return repaired, np.arange(len(repaired)) == 0

    def score(samples, aspects):
        return np.sum((samples[:, None] - bank[None, :]) ** 2, axis=(2, 3)) * 100.0

    monkeypatch.setattr(donor_check, "resolve", reverse)
    monkeypatch.setattr(donor_check, "scores", score)
    return fields, page


def test_disjoint_donors_and_no_changes(monkeypatch):
    fields, page = setup_page(monkeypatch)
    (event,) = donor_check.source_pairs(fields, page)
    assert event["atlas"] == "6"
    assert event["alternative"] == "8"
    assert event["state"] == "alternative"
    assert replay(event["comparison"]["witness"], page)["gap"] > 0
    assert fields[0].readings[0].digit == 6
    for f in fields[1:]:
        f.readings[0].costs[:] = 0.9
    assert donor_check.source_pairs(fields, page) == [event]


def test_preserve_missing_and_refuse_overlapping(monkeypatch):
    fields, page = setup_page(monkeypatch)
    (event,) = donor_check.source_pairs(fields[:-1], page)
    assert event["state"] == "missing_donors"
    assert "comparison" not in event
    fields[1].box = fields[0].box
    with pytest.raises(ValueError, match="overlap"):
        donor_check.source_pairs(fields, page)
