"""Independent donor and sparse-alphabet checks using generated source marks."""

from __future__ import annotations

from copy import deepcopy

import numpy as np
import pytest

from inkproof import atlas, page_glyph, raster, segments


def _render(*, alphabet=atlas.DIGITS, copies=False):
    rng = np.random.default_rng(117)
    fields = []
    for repetition in range(12):
        for digit in alphabet:
            i = len(fields)
            ink = raster.stretch(raster.typeset(digit, "Tinos"), 12, 19)
            if digit != "8" or not repetition or not copies:
                noise = rng.normal(0, 3, ink.shape)
            if digit == "8" and copies:
                if not repetition:
                    same = noise
                noise = same
            patch = np.clip(246 - 220 * ink + noise, 0, 255).astype(np.uint8)
            gray = np.pad(patch, 4, constant_values=246)
            box = (24 * i, 0, 24 * i + 20, 27)
            fields.append(atlas.Field(1, str(i), box, segments.segment(gray)))
    atlas.fit(fields)
    return fields


@pytest.fixture(scope="module")
def established():
    fields = _render()
    assert all(len(f.readings[0].references) > 6 for f in fields)
    assert all(8 in f.readings[0].references for f in fields)
    return fields


def _withhold(fields):
    """Simulate one absent prototype with the actual bank-only template."""
    output = deepcopy(fields)
    raw = deepcopy(fields)
    atlas.fit(raw, adapt=False)
    for f, b in zip(output, raw, strict=True):
        rd = f.readings[0]
        bank = b.readings[0]
        rd.references = {d: refs for d, refs in rd.references.items() if d != 8}
        rd.costs[8] = bank.costs[8]
        rd.templates[8] = bank.templates[8]
        rd.sources[8] = bank.sources[8]
    return output


def test_replicated_sources_exclude_held_out_and_repeated_glyphs(
    established,
):
    fields = _withhold(established)
    page_glyph.supplement(fields)
    for f, old in zip(fields, established, strict=True):
        rd = f.readings[0]
        np.testing.assert_array_equal(rd.generic, old.readings[0].generic)
        assert "replicated" in rd.sources[8]
        seen = {q.strip.marks[0].fingerprint for q in fields if q.fold == f.fold}
        folds = set()
        for ref in rd.references[8]:
            origin = fields[int(ref["id"])]
            mark = origin.strip.marks[ref["mark"]]
            assert ref["box"] == atlas._mark_box(origin, mark.rect)
            assert ref["page"] == origin.page
            assert origin.fold != f.fold
            assert origin.readings[ref["mark"]].anchor == 8
            assert mark.fingerprint not in seen
            seen.add(mark.fingerprint)
            folds.add(origin.fold)
        assert len(folds) >= 2
    costs = [f.readings[0].costs.copy() for f in fields]
    page_glyph.supplement(fields)
    for f, old in zip(fields, costs, strict=True):
        np.testing.assert_array_equal(f.readings[0].costs, old)


def test_established_slots_are_not_replaced(established):
    fields = deepcopy(established)
    page_glyph.supplement(fields)
    for f, old in zip(fields, established, strict=True):
        for d in old.readings[0].references:
            assert old.readings[0].costs[d] == f.readings[0].costs[d]
            np.testing.assert_array_equal(old.readings[0].templates[d], f.readings[0].templates[d])


def test_sparse_repetitions_do_not_establish_alphabet_coverage():
    fields = _withhold(_render(alphabet="138"))
    page_glyph.supplement(fields)
    assert all(8 not in f.readings[0].references for f in fields)


def test_copies_and_unreliable_marks_are_not_sufficient(established):
    fields = _render(copies=True)
    assert all(8 not in f.readings[0].references for f in fields)
    page_glyph.supplement(fields)
    assert all(8 not in f.readings[0].references for f in fields)
    fields = _withhold(established)
    for f in fields:
        if f.readings[0].anchor == 8:
            f.strip.marks[0].fragile = True
    page_glyph.supplement(fields)
    assert all(8 not in f.readings[0].references for f in fields)


def test_another_fold_must_predict_the_ink():
    a = raster.stretch(raster.typeset("3", "Tinos"), 18, 28)
    b = raster.stretch(raster.typeset("1", "Tinos"), 18, 28)
    samples = np.stack([a, a, a, b, b, b])
    aspects = np.full(6, 0.6)
    best = np.full(6, 0.12)
    pool = np.arange(6)
    folds = np.array([0, 0, 0, 1, 1, 1])
    assert page_glyph._replicated(samples, aspects, best, folds, pool) is None
    samples[:] = a
    assert page_glyph._replicated(samples, aspects, best, folds, pool) is not None
    folds[:] = 0
    assert page_glyph._replicated(samples, aspects, best, folds, pool) is None
