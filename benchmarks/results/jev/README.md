# Three readers and an independent learned verifier

[What the classifier receives](../../jev/README.md) · [Scoring protocol](../../jev/PROTOCOL.md) · [Full scores](primary/scores.jsonl) · [Statistics](primary/metrics.json) · [Intersections](primary/intersections.json)

We compared OpenBMB's [MiniCPM-OCR Jev](https://github.com/OpenBMB/MiniCPM-OCR/blob/f8f866102ccfc8b8f8bd5e38549a92624e0cd0dd/docs/minicpm_ocr_jev_en.md) against the original InkProof engine. **Jev was the stronger general reviewer on these six series** by average precision. It received the same localized pixels, one literal claim and an independent Tinos rendering. Its raw consistency output is a score. There is no local calibration for these fields. It never read InkProof's decisions.

The [original evaluation](../README.md) was already public. The retrospective protocol and worker were [committed before the primary comparison](https://github.com/nazeeh111/inkproof/tree/02d3e17e7343e82a3f054d4c434b421443666d77/benchmarks/jev). These data do not tell us whether any pretrained reader saw related material in training.

## Ranking and fixed operating points

| Claim source | Fields | Errors | Jev AP | InkProof AP | Jev true / false alerts | InkProof true / false alerts |
|---|---:|---:|---:|---:|---:|---:|
| Controlled | 1,402 | 279 | .937 | .854 | 279 / 279 | 191 / 38 |
| PP-OCRv6 | 1,402 | 385 | .829 | .623 | 296 / 51 | 12 / 9 |
| Tesseract | 1,402 | 661 | .969 | .914 | 567 / 14 | 127 / 3 |
| Same nonempty reading | 767 | 32 | .414 | .379 | 15 / 12 | 3 / 3 |
| Same reading, both ≥.90 | 658 | 12 | .061 | .256 | 0 / 2 | 0 / 3 |

The cutoff for Jev was 0.5. InkProof used its frozen triage rule. For controlled errors, reaching 80% recall required inspecting an estimated 16.7% of fields with Jev and 19.3% with InkProof. These are queue fractions, without reviewer timing. Jev's AP lead persisted on each leave-one-series-out subset. Its paired gain had a 95% whole-series resampling range of +.003 to +.205. Treating the two weather series as one cluster widened the ambiguity at the lower end to zero. Both analyses used 4,000 draws. The stronger signed PP signal on Tesseract's claims reached .993 AP. The [later table profile](../profiles.md) was developed with access to this collection.

## Forced choices versus actual disagreements

With one correct answer and a controlled foil supplied, Jev chose correctly **1,345/1,402** times. The corresponding counts were 1,324 for render-adjusted CTC, 1,323 for raw CTC, 1,265 for InkProof and 1,244 for [fitted Scribe.js](../../scribe/). Jev's 95% paired difference from raw CTC ranged from −0.19 to +4.55 percentage points. Every comparison used the same boxes. Performance depends on preprocessing, typeface choices and the strings on offer.

For the **635 natural PP versus Tesseract disagreements**, neither reading matched the reference in 347. Jev preferred the correct reading 238 times. Using that preference to replace PP would fix two and harm 46 previously correct entries. Applying it to Tesseract would fix 236 and harm four. On this panel, simply keeping PP in those 635 disagreements would preserve 282 correct readings. These counts include literal differences in spaces and mark height. Neither the forced choice nor any of these policies applies a repair inside the product.

## The cases worth inspecting

The following analysis joins the three-reader and later table ledgers **after** seeing the scores. In the 658 high PP–Tesseract agreements the 12 discrepancies consist of ten spacing differences, one [contested digit](../reading-check/) and a single change of punctuation beyond height. Jev scored the common reading higher than the reference on all 12. Only one of the 12 passed the original [number grammar](../alternatives.md). A field can therefore be anomalous even without a visual model.

* **[Aberdeen, 1922](../../../examples/aberdeen/)**. All three readers gave `028-0` at word scores ≥.90. Jev separately scored the dash .97069 and the raised point .93318. Both passed. The PP dash's own score was only .58436. The later table profile predicted the location and shape from outside a fully covered cell and found support for `028·0` at reveal. It was developed with this case. The original verifier abstained.
* **[Birr Castle, 1873](../../../examples/birr/)**. All three read `197`. Two scores exceeded .99. Jev rejected both `197` (.01489) and `·197` (.00328). Choosing the larger score would agree with the missing point. A low score on a reading does not tell us which edit is warranted.

Among 691 high PP–Vision agreements, 17 changed a mark beyond spaces and point height while leaving the digits intact. Jev's cutoff found 16, the later table profile found 13, and their union found all 17 with four false alerts against the 669 literal matches. The table profile also proposed a dash in place of a point once. These are selected intersections and not estimates of future yield. [Every disagreement and hypothesis](primary/intersections.json) · [Example scores](../../../src/inkproof/demo/judge.json)

## Cost and exact recovery

The [smoke test](https://github.com/nazeeh111/inkproof/actions/runs/50604212060) passed all three official probes. The [first panel run](https://github.com/nazeeh111/inkproof/actions/runs/50604827762) had two orderly timeouts. [42 fields](https://github.com/nazeeh111/inkproof/actions/runs/50632878824) and [120 fields](https://github.com/nazeeh111/inkproof/actions/runs/50632883014) were then evaluated in disjoint slices. Exactly 32 saved blocks cover the 1,402 fields with **3,772** candidate calls, reusing repeated spellings within a crop. All workers passed the three probes before scoring.

The sum of measured scoring-block durations was 30,391.59 seconds, averaging 8.06 s per candidate on mixed four-thread Linux CPU workers. This is aggregate worker time excluding most setup, probe and transfer costs. Some jobs ran in parallel. Peak child RSS on successful jobs reached about 8 GiB. Actual CPU time and memory on timed-out jobs were not captured at shutdown. A slower verifier may still help in a targeted escalation step.

After installing InkProof, run from the checkout. No model, account or network is required for this arithmetic check.

```sh
python benchmarks/jev/intersections.py
python benchmarks/jev/project.py primary runs/jev-primary.jsonl
python benchmarks/jev/analyze.py runs/jev-primary.jsonl benchmarks/results/jev/primary/*.txt > runs/metrics-jev.json
```

The [projection and analyzer](../../jev/) check the input identities, reference probes and scores before joining labels. The first command also verifies the saved per-candidate probabilities, three-reader intersections and packaged demonstration scores. Use [full inference instructions](../../jev/README.md) to regenerate model outputs. Uncertainty intervals and the last digits of arithmetic summaries can vary by library build.
