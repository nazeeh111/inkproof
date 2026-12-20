# A digit that appears and a comma that disappears

[Inspect the two margins](https://nazeeh111.github.io/inkproof/#aperture) · [Method](../../docs/research/ctc-window.md) · [All 600 development fields](../../benchmarks/results/attribution/wider/)

Open **Boundary test** to try the four combinations of real and white margins. The same central samples remain in place. The table lists the actual portable PP-OCRv6 outputs from an arm64 Mac. Click a field to inspect the recording, cut coordinates, alternative geometric explanations and model scores.

| Field | Original | White margins | Left only | Right only | Both | External text |
|---|---|---|---|---|---|---|
| [1918, row 13](f069ac074d9b533d7b520eaa1b251640.json) | 7,1 | 7,1 | 7,1 | 7,18 | 7,18 | 7,18 |
| [1906](3771deb5bc7bfa5a94b0c9907f9e097b.json) | 745,1 | 745,1 | 745,1 | 745,1 | 7451 | 745,1 |
| [1918, second example](8e31c404c44e2b9b4752d887805aa9ff.json) | 4,2 | 4,2 | 4,2 | 4,28 | 4,28 | 4,28 |

Adding the right margin alone recovers the last 8 in two selected examples. In the middle example the comma survives either margin on its own. Both together cause its omission. These are examples of model behavior on fixed inputs. The entered value of a financial or scientific field cannot be inferred safely from a vote between these views.

On the 1918 fields the [geometric rule](../../docs/research/aperture.md) requests inspection without a submitted reading. It cannot identify the digit or establish whether any visible marks are part of this field. Each right-side warning can be checked using a disclosure of 646 samples. Choose **Export edge evidence** to save a receipt. The extra columns can also create a convincing false suggestion.

The ordinary workbench comparison uses the original benchmark's native model adapter. The four controlled margin interventions and this table use [integer resampling](../../benchmarks/reproduction/READER.md). The browser tests geometry locally. The three bundled OCR recordings are tied to the actual original and masked source samples by [the packer](../../tools/aperture_cases.py). For private images you can run the optional reader locally.

## Reproduce a recording

Use the [reader setup](../../docs/reader.md). In the saved controls the whole expanded PNG is the source page. Its inner box is relative to the top left of the PNG. The [coordinate ledger](../../benchmarks/results/attribution/context/coordinates.jsonl) maps each crop to the Mannheim scan. Add the upper-left coordinate of the expanded box to any receipt coordinate.

```sh
id=f069ac074d9b533d7b520eaa1b251640
inkproof aperture "benchmarks/results/attribution/context/images/$id.png" --box 27 0 153 55 --models models -o controls.json
```

Historical material from Mannheim University Library. Annotation credit goes to Schmidt, Kamlah, Weil and Shigapov, [Reichsanzeiger-GT 1.0.0](https://doi.org/10.5281/zenodo.10144428). The [source and attribution notice](../../benchmarks/gazette-confirm/NOTICE.md) applies to these crops. White coverings, alternative masks and proof visualizations are added for this analysis.
