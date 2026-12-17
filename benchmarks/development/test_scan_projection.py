"""Invariants of the mark adviser, independent of any transcription."""

from __future__ import annotations

import cv2
import numpy as np

try:
    from inkproof import scan_projection as model
except ImportError:
    import scan_projection as model


def test_reorder_scope_and_abstention_input(monkeypatch):
    def scores(samples, aspects):
        x = np.full((len(samples), 10), 210.0)
        x[:, 8] = 0.0
        return x

    monkeypatch.setattr(model, "scores", scores)
    costs = np.full((6, 10), 0.18, np.float32)
    costs[:, 6] = 0.02
    costs[:, 8] = 0.035
    costs[4, 8] = 0.081
    costs[5, 8] = 0.01
    untouched = costs.copy()
    sample = np.zeros((6, 28, 18), np.float32)
    rerank, changed = model.resolve(costs, sample, np.ones(6), [7, 8, 17, 18, 10, 10])
    assert changed.tolist() == [False, True, True, False, False, False]
    assert np.array_equal(costs, untouched)
    assert np.array_equal(rerank[~changed], costs[~changed])
    assert np.all(rerank >= costs)
    assert np.max(rerank - costs) <= model.MAX_REORDER + 1e-7
    assert rerank[changed].argmin(axis=1).tolist() == [8, 8]


def test_avoid_inference_when_already_separated(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Unnecessary gradient scoring")

    monkeypatch.setattr(model, "scores", forbidden)
    sample = np.zeros((4, 28, 18), np.float32)
    costs = np.full((4, 10), 0.11, np.float32)
    costs[:, 2] = 0.05
    result, changed = model.resolve(costs, sample, np.ones(4), [10, 12, 11, 14])
    assert np.array_equal(result, costs)
    assert not changed.any()


def test_rebuild_weights():
    cv2.setNumThreads(1)
    frozen = model._model()
    fresh = model.train()
    assert fresh[0].shape == (631, 10)
    assert fresh[1].shape == (10,)
    for a, b in zip(fresh, frozen, strict=True):
        assert np.isfinite(a).all()
        np.testing.assert_allclose(a, b, atol=1e-8, rtol=1e-8)


def test_dense_vs_single_batch():
    samples = np.random.default_rng(82).random((529, 28, 18), dtype=np.float32)
    aspects = np.linspace(0.36, 0.72, len(samples))
    weights, offset = model._model()
    expected = offset - model._features(samples, aspects) @ weights
    expected -= expected.min(1, keepdims=True)
    np.testing.assert_allclose(model.scores(samples, aspects), expected, rtol=1e-9, atol=1e-9)
    assert model.scores(samples[:0], aspects[:0]).shape == (0, 10)
