# Does a different contrast treatment change the comparison?

In the first [frozen run](../README.md) all the quarterly weather crops became blank for the published [VFV word adapter](../../vfv/README.md). After seeing that failure, we reran **every** controlled primary claim. For this diagnostic, disable VFV's denoising and first scale the grayscale input with the same per-crop [photometric normalization](../../../src/inkproof/raster.py) used by InkProof. Keep word locations, source pixels, submitted strings, typefaces, search and aggregation fixed.

| Processing | Blank crops | VFV viewer AP | VFV export AP |
| --- | ---: | ---: | ---: |
| Prespecified | 277 / 1,402 | .225 | .218 |
| Contrast and denoising changed | 0 / 1,402 | .315 | .264 |

The adapted viewer score improved on five of six series and fell from .318 to .276 on the observatory scans. On the quarterly scans, AP went from .199 to .349. The original InkProof score was .854 overall and .444 on that series. No fitted field returned an error in either completed ledger. An input pipeline that erases the evidence can materially distort a comparison. This follow-up changes two factors simultaneously and uses grayscale word regions with a common font bank. It cannot establish the effect of either change alone or rank complete PDF products.

[Every component score](capture.jsonl) · [Aggregate and series results](metrics.json) · [Rerun code](../../vfv/diagnostics/contrast.py)

## Run history

Two attempts stopped with a font-open error before completing the fourth page. The three finished census pages were retained. For subsequent pages, the adapter loads the same font bytes into memory, reopens them through seekable streams and resets its cache per page. A later session interruption resumed at the seventh page. The completed ledger has every original field exactly once. Wall times include machine contention. Different platform font libraries can affect the search.

## Reproduce

The first command checks the saved record offline, including input hashes and the two score formulas. From the repository root, generate a fresh capture with the remaining commands. The adapter download accesses the pinned public repository.

```sh
python -m benchmarks.vfv.diagnostics.report
python benchmarks/vfv/download.py runs/vfv
python -m benchmarks.study.prepare benchmarks/corpus/pages.jsonl runs/prepared-primary
python benchmarks/vfv/diagnostics/contrast.py runs/vfv runs/prepared-primary/claims.jsonl runs/contrast
python -m benchmarks.vfv.diagnostics.report runs/contrast/capture.jsonl
```
