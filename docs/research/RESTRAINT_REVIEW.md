# InkProof equivalent-pair evidence review

**PASS for the current remedy, 2026-12-17.** The original high-severity finding in `docs/research/EXPERIMENT_AUDIT.md:46–50` remains **FAIL** for release `3f89a65aebcaf40da26beb05ba4047b91f6716af`. The current evidence resolves the missing support for this one result. This decision leaves the historical audit and its other findings unchanged.

## Intended behavior

`benchmarks/PROTOCOL.md:23,49` calls for no decisive preference when equivalent alternatives have identical renderings. The audit requested stable inputs, exact candidate pairs, the procedure, all 15 outputs and an executable check of zero preference and abstention. The public result limits its claim to five fields with three checks apiece (`benchmarks/results/README.md:33`). An abstention alone would permit a nonzero preference, so I required both conditions and checked that the two rendered alternatives coincided.

## Observations

- Child packet `9cec883063046a2f7d47345849857444851919b79fc99b1c1270945c23988117` passed `stack+ review verify` with `--current` before and after replay. It reported one ancestor and no stale files.
- I selected the first negative word on each generated development print page. The five field IDs and both spellings per field matched `benchmarks/results/restraint/first-log.txt:4–8`. Each box was inside its image and contained nonuniform pixels. I computed SHA-256 directly from each PNG. All five digests matched both the development catalog and the corresponding ledger entries.

| Development font | Field | ASCII spelling | Ledger lines |
| --- | --- | --- | --- |
| Barlow-Medium | r4c5 | `-34186.17` | 1–3 |
| Lato | r1c4 | `-459.62` | 4–6 |
| Lora | r1c2 | `-1.5` | 7–9 |
| CrimsonText | r1c1 | `-3` | 10–12 |
| Inconsolata | r3c1 | `-484.594` | 13–15 |

- From `outputs/inkproof`, `python -m benchmarks.equivalence` exited successfully with “All 15 fixed tests tied and abstained.” Python 3.12.13 loaded the checkout's `src/inkproof/duel.py`. The executable checks each decision, the trial and family counts, and agreement with the saved ledger (`benchmarks/equivalence.py:18–68`). The separate test in `benchmarks/reproduction/test_audit.py:156–179` also asserts all three outcomes. I inspected that test without running unrelated audit cases.
- I separately reconstructed each pair and called the SDK directly. Each site supplied an ASCII self-pair, ASCII hyphen-minus versus U+2212, and the reversed pair. **15 of 15** returned `preference = 0`, `status = "abstain"` and `visible_difference = false`. The reconstructed JSONL matched `benchmarks/results/restraint/fields.jsonl:1–15` byte for byte, SHA-256 `0367b338be1ede536b9b46b49932294ea37c08593bcc523b4953f89dc8b89a19`.
- The SDK deliberately normalizes the minus sign (`src/inkproof/numeric.py:23–25`). The comparison returns false for visible difference and zero preference when the candidate arrays agree pixel for pixel (`src/inkproof/comparison.py:33–44`). An early alignment failure would omit that visible-difference field and fail the check (`src/inkproof/duel.py:21–30,41–50`).

## Limits

The first log summarizes five sites. The complete ledger is explicitly a later repeat (`benchmarks/results/restraint/README.md:3–7`). This verifies the result now and cannot establish the date or exact execution history of the original run. The standalone replay copies image hashes from the catalog, which is why I independently checked the image bytes. These are five development sites, ten ordered sign comparisons and five self-pairs. The evidence supports this narrow engineering check only. It provides no estimate of performance on other ambiguous characters or unseen data. This was a same-model review using the local SDK. No holdouts were used.
