# Plus signs and narrow fours

The previous rule compared the first half of a candidate with the columns after the center column. With an even width it assigns one more column to the first half. A central vertical stroke can then appear unbalanced even in a symmetric plus. Tall fours can have the opposite problem, satisfying a test meant for shorter plus signs.

The alternative in `plus_shape.py` checks that both central strokes are present, the four corners are relatively empty and the candidate is short compared with nearby full-height numerals. It inspects the pixels only, without consulting whether the transcription starts with a sign. The height criterion is specific to the digit-field setting. It is inappropriate for an isolated plus, oversized signs or equations containing many levels.

Replace the old `elif hh <= 1.015*height ...` block in `segment`, leaving the small-mark and final digit cases in place.

```python
elif plus_shape(cut, height):
    kind = "+"
```

Run `combined.py` with the same development manifests as `replay.py` against the original segmenter. It reclassifies the existing plus and digit candidates before fitting the atlas, and leaves punctuation and mark boundaries alone. The source code in `plus_shape.py` is the entire replacement helper.

The development check here counts eligible positions in fields with matching mark counts. It observed 6,379 digit-or-plus candidates, including 170 printed plus signs. The previous rule recovered 137 pluses and mistook three fours for pluses. The revised rule recovered 169 pluses with no false pluses among the eligible development positions. The thresholds were chosen while examining these same cases. These are development diagnostics.

| Proposal method | Field errors out of 1,475 | Clear print | Fax | Microprint | Government PDF |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original atlas | 162 | 6 | 19 | 137 | 0 |
| Bounded reranker | 123 | 6 | 18 | 99 | 0 |
| Revised sign check alone | 130 | 0 | 4 | 126 | 0 |
| Revised sign check with reranker | 89 | 0 | 4 | 85 | 0 |

The revised sign check changes the eligibility of source patches for the atlas, so its effect need not equal the number of previously missed signs. Of the incremental 41 exact-field recoveries from the reranker after fixing signs, 35 came from the smallest Barlow Medium sheet. This accumulation on one sheet is an important limit.

## Additional control

After selecting the rule, a separate render sweep exercised the seven engine faces. It generated `+46`, `460`, `9+80` and `44.4` at six nominal digit heights from 11 to 32 pixels and four offsets with light blur. One of 672 generated fields had a mark-count mismatch. Among the 2,349 remaining positions there were 335 actual plus signs. The original check missed 60 and added two false pluses. The revised check missed two, both in Cousine, and added none. The sweep uses familiar font files and repeated strings. Treat it as a mechanism check only. See `stress_plus.py` and `stress_plus.json`.
