# Independent reproduction findings

A fresh GPT-6 session reviewed the [frozen design](../STUDY.md) and reran the verifier from commit `9dfbe4354949a7bd03cd80b0210fdd2bb0e195f1`. This was a **same-model review**. Independent human reproduction and human adjudication of the historical scans remain outstanding. The review reused PP-OCRv6, Tesseract and VFV captures. It did not rerun the OCR engines or VFV font search.

## Reproduction

All 13,458 held-out rows matched byte for byte. Every decision and suggestion agreed. The review checked 680 verifier calls, 22,430 field submissions and 4,486 separate closed pairs. Only grayscale pixels, field IDs, rectangles and one claimed reading per field reached each detection pass. The replay excluded timing and memory use from equality checks.

| Held-out cohort | Fields | Errors injected | Ledger rows | Checked metric values | PR points | Controlled AP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Real documents | 1,402 | 279 | 4,206 | 3,048 | 4,645 | 0.85354478 |
| CORD receipts | 924 | 182 | 2,772 | 2,078 | 4,011 | 0.76272388 |
| Generated sheets | 2,160 | 432 | 6,480 | 3,167 | 6,096 | 0.84878163 |

The [separate evaluator](audit.py) matched all recorded metrics, including the eight coded target decisions, calibration bins, ablations, family sensitivities and 4,000-draw paired intervals. Counts and decisions were exact. Numeric summaries and precision–recall points used an absolute tolerance of 1e-10. The two development cohorts also matched across 2,158 metric values and 2,414 PR points. NICS inference was replayed. Generated development records were rescored from disk.

## Interpretation

- The primary AP gain over the best independent comparator was 0.00288. The paired 95% interval was [−0.05163, 0.08068]. The ranking target was missed.
- Scope, expected review effort and recorded steady throughput met their targets. Safe alerting, selective reliability and calibration missed. Of 229 flags, 191 were true. The verifier proposed 16 incorrect changes on 1,123 clean fields. ECE was 0.06441.
- The natural consensus target was missed. Of 767 nonempty agreements, 32 were wrong. Only three were flagged, alongside three false alarms. None of the 12 high-confidence wrong agreements were flagged.
- All 1,402 VFV pairs matched their source claims and both scores could be reconstructed. The 277 quarterly weather fields had no black pixels after VFV preprocessing. They retained finite viewer and export anomalies of 1.0 and 0.8. No failed fit required the 0.5 fallback.
- Thirteen deliberate record or calibration changes were rejected. The SDK abstained on all 15 equivalent-reading probes across five development fonts. These are engineering checks.

## Field ledger SHA-256

- [Real documents](../results/primary/fields.jsonl) `acb2fee0359c2717b3e500218b48ecd102515c6ef41e488ef8c4fd676a48ecbd`
- [CORD receipts](../results/receipts/fields.jsonl) `a625ccec088ee32cf3e30a512f7eee4c874c538053b50d3a0471bfaec1671e15`
- [Generated sheets](../results/sheets/fields.jsonl) `deffa045db73bb928865399345f6245ddce86f62f83f46d15dd1ff36ddcb970f`

The [digest manifest](digests.json) also pins the OCR captures, VFV output, archived runtime records, annotations and frozen source manifest. [Reproduction commands](README.md) run entirely from the repository root.

## Platform sensitivity

A separate [public Linux replay](https://github.com/nazeeh111/inkproof/actions/runs/50014320610/job/154171665854) used CPython 3.12.16 on x86-64. It reported no changed decisions or suggestions. Some numerical values, including 20 primary comparison gaps, changed. All three controlled AP values agreed within 1e-12. See the [captured differences and timings](linux.json). This was a comparison using stored recognizer outputs. The [more stringent macOS comparison](primary.md) also checks all serialized bytes.
