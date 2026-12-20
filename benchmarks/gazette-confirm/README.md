# Gazette supplementary holdout

This package supports a probability sample for an internal follow-up study of punctuation location. The earlier panel motivated new work on the same publication. The [protocol](PROTOCOL.md) defines selection, information available to a predictor, the primary catalog, and a separate visual sensitivity check. The [attribution notice](NOTICE.md) covers the scans and transcriptions.

**Before prediction lock, expose only the contents of blind/.** Keep all other files and this package outside the predictor's workspace. The hashes verify file identity. The files are unencrypted. Each line of [inputs.jsonl](blind/inputs.jsonl) has three fields. The opaque id identifies an observation, image is relative to blind/, and n_digits gives the ASCII digit count. Return 0 for no internal mark, otherwise return the number of digits preceding the mark. Every input belongs in the primary denominator, including failed reads and abstentions.

## After prediction lock

The [source and screening report](sealed/REPORT.md) explains the actual sampling coverage, attrition and dependence. Merge decisions one to one on id with [labels.jsonl](sealed/labels.jsonl). The reference mark is an integer in [0, n_digits). The original label, its unpunctuated digits and its symbol remain unchanged. The visual observation and flags document a separate reading. For the secondary analysis only, keep screened equal to true. The external source used two successive human corrections of machine output. The crop check is one Codex GPT-6 reading. Correlated errors and earlier exposure to these public images remain possible.

The inverse design weight is weight_num divided by weight_den. The original first-order inclusion probability is pi_num divided by pi_den. Use [design counts](sealed/design.json) and [the summary](sealed/summary.json) to identify the supported population. The scan field identifies a publication image that can be a spread. Accounting for positions on the same image is important. Neither design weights nor the second screen establish performance beyond the sampled source family.

[frame.tsv.gz](sealed/frame.tsv.gz) records every formerly eligible source position. The key combines the original image stem, zero-based table index and zero-based cell index in document order. Box coordinates are [left, top, right, bottom) in original JPEG pixels. The hits column records every earlier rectangle intersected on the same image. [previous.tsv](sealed/previous.tsv) covers the full older draw including rejected fields. [pages.jsonl.gz](sealed/pages.jsonl.gz) records original page eligibility and all earlier line and label filters. The compact package omits original page images, third-party source ZIPs and regenerated inspection sheets.

## Integrity and replay

The standalone checks need Python 3.12 and [Pillow](requirements.txt). The original environment used Python 3.12.13 with Pillow 13.0.0. Use a clean Python environment with dependencies from requirements.txt. Run these commands from the extracted package root. The implementation reads only local files. The source scans and annotation archive are unnecessary for these standalone checks.

```sh
shasum -a 256 -c --quiet INVENTORY.sha256
python -B methods/audit.py
python -B methods/controls.py
```

The audit checks covered and uncovered units, prior intersections, probability allocation, independent permutation reconstruction, source-key identity, all visual decisions and anonymous PNGs. The negative controls give an auditor altered in-memory records from the actual sample and then recheck the unchanged files.

For a source replay, the [source manifest](sealed/originals.json) pins the release ZIP and original JPEGs. Use a cache containing release.zip and each source image under its scan stem with a .jpg suffix. The optional --prior path points to the earlier local preparation directory. It checks all earlier source keys, labels and geometry against the original project records. Without --prior the release ZIP, pinned JPEGs and committed earlier-exclusion roster are sufficient. Set CACHE to your local directory of upstream files. Set PRIOR to the previous panel directory containing custody/ and source_audit/ for the optional comparison.

```sh
python -B methods/audit.py --cache "$CACHE"
python -B methods/audit.py --cache "$CACHE" --prior "$PRIOR"
python -B methods/prepare.py --cache "$CACHE" --sheets
```

The source replay traverses the fixed XML population and decodes one original scan at a time. It compares regenerated eligibility, boxes, metadata, draw, PNGs and numbered review sheets to the committed data. Different JPEG, font, compression or PNG libraries can change checksums. The final command optionally saves the unannotated visual sheets in readback/. They use integer enlargement for viewing only. Give these sheets to a new reader with the flag definitions in the protocol and keep any new observations separate.

The commitment sequence is [before sampling](BEFORE_SAMPLE.sha256), [anonymous inputs](BLIND.sha256), [draw and sheets](DRAW.sha256) and [visual readings](OBSERVED.sha256). The final inventory covers the packaged artifacts except itself. Its SHA-256 must be verified against the study record separately. These are identity checks. The chronology is documented by the preparation process.
