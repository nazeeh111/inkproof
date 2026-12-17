# Does a new proposal have better support in the image?

A reversal in the discriminant model says which competing reading deserves inspection. It cannot establish that the new reading explains the original raster better. The separate `source_check.py` probe compares the two readings in their actual source coordinates. It uses the original sign rule so its predictions correspond to `replay.json`.

First change only the nominated glyph in the full field reconstruction. Preserve the original atlas geometry and appearance for both competing glyphs. Next fit a second set of shapes from other regions of the same page. Each selected donor lies outside the target fold, has a non-fragile segmentation and a height of at least eight pixels, and has an auxiliary top-two discriminant gap of at least 40 and an unadapted font-bank cost for the auxiliary class below 0.18. This second bank uses no transcription labels. Use the atlas trimming rule to average three or more examples of each class. Both donor eligibility and trimming use only single-mark costs. Using an adapted cost for a donor would permit the disputed patch to influence that donor through another fold. Evaluate both a 70% mix of these source prototypes with existing templates and a pure source-prototype comparison. Report unavailable pairs separately.

A preference means strictly lower squared error against the observed source patch. A stable preference also survives the four tested half-pixel offsets and the alternate blur and would require at least two arbitrary pixel replacements to erase the nominal disadvantage. These calculations apply only to the fitted arrays. The donor model and the auxiliary proposal share a classifier, so even good agreement is dependent evidence.

Out of 92 reordered marks, 66 belonged to fields with a simple one-to-one alignment to the reference. The table conditions further on the 65 where the proposed change actually repaired the digit. Selection based on the known reference makes this a mechanism check. There is no estimate of an operating precision in these columns.

| Shapes compared for the 65 recovered digits | Available | Favor the new reading | Stable for the new reading |
| --- | ---: | ---: | ---: |
| Original atlas | 65 | 12 | 0 |
| 70% donor average | 63 | 55 | 8 |
| Donor average only | 63 | 52 | 32 |

The sole alignable reversal that replaced an error with another error had no supporting physical comparison in any variant. Of all 92 reversals, 35 were stable using the pure donor shapes. Three came from fields without safe reference alignment. Do not count those three as successful repairs.

This matters for the user experience. A change in the class ranking can leave the original rendered glyphs inconsistent with the new reading. The secondary comparison can expose that inconsistency or show disjoint examples that support the new reading. Keep both comparisons visible and request a human decision.

Run `source_check.py` with the same two development manifests as `replay.py`. See `source_check.json` for the exact counts. The sensitivity checks do not constitute a guarantee against resegmentation, geometric ambiguity or common mistakes in the donor labels.
