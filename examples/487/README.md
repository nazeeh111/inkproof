# The 487 test

[Open the interactive comparison](https://nazeeh111.github.io/inkproof/#twins) · [All bare agreements](../../benchmarks/results/separator/agreements.jsonl) · [How this pair was chosen](../../benchmarks/separator/AGREEMENTS.md)

Two documents, one apparent reading. One field contains a leading mark. **How much of the image do you need to challenge the reading?**

| | A · [1918 Gazette](../../benchmarks/gazette/blind/images/acba076384f6251af912319fa0df04a6.png) | B · [1873 Birr Castle](../../benchmarks/birr-pairs/views/db2757a78d88315ca755bcefc89c6f84.png) |
|---|---|---|
| Reference | `487` | `·487` |
| PP-OCRv6 small | `487` at .99984 | `487` at .99971 |
| Apple Vision revision 3 | `487` at 1.0 | `487` at 1.0 |
| Tesseract English | `487` at .94 | `EF]` at .35 |
| Source | 1918_72_0794, row 20, column 12 | Printed p. 20, May 5, column 3 |
| Half-open box on scan | [4901, 3671, 5027, 3726) | [799, 848, 855, 880) |
| Image size | 126 × 55 | 56 × 32 |
| Required rows | [15, 38) | [10, 24) |
| Certain ink / paper | ≤126 / ≥173 | ≤162 / ≥182 |
| First-run cost | 0 | 4 |

The field intensities, contrast rule and row estimate are the only inputs to this first calculation. For each, ask whether the image can be blank or its first uninterrupted stretch of occupied columns can span the required vertical band. B needs **four** changes to certain samples to permit either interpretation. With two changes allowed, **126 of 1,792 sites** suffice to exclude both. The other 1,666 sites can be reassigned freely. An independent lower bound shows that no smaller disclosure could work for that question. At allowances of 0, 1 and 3, the corresponding minima are 42, 84 and 168.

This says that something short comes first. It cannot tell a point from an unrelated speck, prove that an initial short stroke is a separate character, or verify the glyphs 4, 8 and 7. A's zero does not establish absence of punctuation. If we additionally condition on three separated digits and a low point on A or a raised point on B, there is a single compatible position for each, including unmarked as a candidate. **Try changing A to a raised-point style.** A second position fits without a conflict. B's stored pixels contain exact repeats. Counting them together permits a rival with fewer changes.

## Check it independently

The small checker takes raw luminance bytes in row-major order. Without the source it checks sufficiency of the disclosed values only. With the source it can also check the exclusion distance, attaining edits and size lower bound.

```sh
python -I -S tools/check_leading.py examples/487/first-B.json
python -I -S tools/check_leading.py examples/487/first-B.json --crop examples/487/crop-B.gray
python -I -S tools/check_leading.py examples/487/first-A.json --crop examples/487/crop-A.gray
inkproof evidence benchmarks/birr-pairs/sources/1873-002.png --box 799 848 855 880 --budget 2 --bare
python tools/paired_demo.py --check
```

For the last check, supply `--gazette-pages` with the verified Mannheim JPEG directory to bind the surrounding context in A to the original scan. Otherwise it compares the central crop to the released blind field. The context files are 378 × 162 and 168 × 72 native luminance measurements. A and B come from the same public images used by the readers. The white outer frame of the archived Birr PNG was excluded in the native comparison. The B answer comes from two shuffled machine readings. A has an externally human-corrected transcription and a separate machine screen.

## Selection and the strongest shortcut

This pair was selected after seeing the outcomes. Among identical bare strings of 2–6 ASCII digits returned by PP and Vision, with both native scores at least .90, the strings `307`, `487` and `495` occurred both on a true integer and on a marked field. We inspected these overlaps and picked an example where the point is independently visible. The two score scales are different. Neither is a calibrated probability that both systems are right.

| High-score bare agreements | Fields | Actual omissions | Located by full fit | Located after edge test | Wrong flags after edge test | Unresolved after edge test |
|---|---:|---:|---:|---:|---:|---:|
| Birr | 45 | 45 | 32 | 32 | 0 | 13 |
| Gazette | 166 | 0 | 0 | 0 | 0 | 96 |

Before the [edge ownership check](../../src/inkproof/contamination.py), one correct Gazette integer was flagged. Afterward 70 were explicitly compatible only with the integer. Merely checking the first fifth of the ink span recovered all 45 Birr omissions but wrongly flagged 12 Gazette fields. At any native score the ownership test recovered 40 of 56 Birr omissions. It placed no marks on the 205 Gazette fields, one of which had the wrong digits.

**Publication alone separates all the high-score errors in this example.** No accuracy estimate for other scans follows. The [controlled relay](../../benchmarks/extractors/relay/) instead holds page, units and digits fixed. Neither design establishes all-domain superiority.

[Capture validation and analysis](../../benchmarks/separator/agreements.py) · [Birr agreement study](../../benchmarks/results/matched/) · [Additional Vision capture](https://github.com/nazeeh111/inkproof/actions/runs/50648634958)

## Source credits

The British Meteorological Office published the Birr observations in the *Quarterly Weather Report*, Appendix III. See [Birr provenance and archive links](../../benchmarks/birr-pairs/PROVENANCE.md). The German Imperial Gazette page comes from Mannheim University Library. Its [Reichsanzeiger-GT 1.0.0](https://doi.org/10.5281/zenodo.10144428) labels are by Thomas Schmidt, Jan Kamlah, Stefan Weil and Renat Shigapov. See [attribution, CC BY 4.0 license and modifications](../../benchmarks/gazette/NOTICE.md). The interactive overlays, enlargement and temporary masking are review aids. They do not modify the benchmark crops.
