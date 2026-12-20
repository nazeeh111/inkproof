# The price of a wider view

[Reveal the clipped edge interactively](https://nazeeh111.github.io/inkproof/#aperture). The third view to inspect is a counterexample. The original crop reads `745,1`. The wider crop loses the comma, and the greedy score rises from .95875 to .99984. Only the displayed pixels enter the geometric test. Recorded OCR scores stay separate.

A model can read the visible pixels correctly and still fail on the full field. On two of the 600 newly drawn positions the external transcription includes a final digit missing from the original aperture. We noticed this after scoring. This is an exploratory diagnostic, separate from the [registered results](../).

For **all 600** positions add `floor(height / 2)` columns to each side, stopping at a source boundary. Change no vertical bounds or center samples. Rerun the same methods with the same digit counts. The extra pixels come from original source JPEGs whose SHA-256 and grayscale digests were verified. The [coordinate ledger](../context/coordinates.jsonl) identifies both the expanded rectangle on the full scan and the original rectangle inside it.

| Field | Original view | Wider view | Unconstrained PP read |
|---|---|---|---|
| `4,28` | ![Original 4,2](../../../gazette-confirm/blind/images/8e31c404c44e2b9b4752d887805aa9ff.png) | ![Wider 4,28](../context/images/8e31c404c44e2b9b4752d887805aa9ff.png) | `4,2` → `4,28` |
| `7,18` | ![Original 7,1](../../../gazette-confirm/blind/images/f069ac074d9b533d7b520eaa1b251640.png) | ![Wider 7,18](../context/images/f069ac074d9b533d7b520eaa1b251640.png) | `7,1` → `7,18` |

Both recoveries are genuine. **Automatically widening every crop damaged more literal readings than it recovered.** Exact PP transcripts fell from 570/600 to 522/600. For the conditional location decision it fixed both prior mistakes and introduced three new ones. The 595 decisions that agreed across views were all right in this draw. We discovered this after looking at results. Errors shared by both views could easily survive a consistency gate.

| Position method | Original right / wrong | Wider right / wrong | Wider abstentions |
|---|---:|---:|---:|
| Raw fit | 108 / 39 | 75 / 22 | 503 |
| Edge attribution | 84 / 2 | 15 / 1 | 584 |
| Margin | 446 / 108 | 402 / 138 | 60 |
| Thin filter | 550 / 26 | 512 / 54 | 34 |
| Greedy PP | 587 / 0 | 535 / 4 | 61 |
| Conditional PP | 598 / 2 | 597 / 3 | 0 |

Agreement does not repair the geometry. The same leading-mark error on `5,27` survives both views. Requiring agreement here would keep 15 correct decisions and that false proposal. [Every transition](metrics.json) includes the whole population sample and, separately, the visual-screen subset and clipping notes.

## Reproduce

The blind list has the same bytes as the original roster, but resolves relative paths under **context**. Its hash alone cannot certify which pictures were seen. The [scorer](../../../attribution/wide_scores.py) checks crop hashes, coordinate transformations and the binding of both prediction streams. Run the full check with an installed development environment. Use a fresh output directory.

```sh
python -m benchmarks.attribution.widen
python -m benchmarks.attribution.wide_scores
python -m benchmarks.attribution.predict benchmarks/results/attribution/context/inputs.jsonl runs/wide 03eafd365459d8e8646507ca8a0161062895934096a023d249ff8bc24c8ec614
python -m benchmarks.attribution.wide_scores --geometry runs/wide/geometry.jsonl
```

To reconstruct the margins pass `--cache "$CACHE"` to the first command, using the pinned original scans described in the [source package](../../../gazette-confirm/). To reproduce the PP readings use the [same decoder](../../../separator/CTC.md) on the contextual images.

```sh
python benchmarks/separator/ctc.py --inputs benchmarks/results/attribution/context/inputs.jsonl --models "$MODELS" --out runs/wide/ctc.jsonl
```

The [attribution notice](../../../gazette-confirm/NOTICE.md) applies. The Mannheim University Library scans have been cropped on the native grayscale grid. Historical transcriptions follow the external labels unchanged.
