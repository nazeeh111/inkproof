# What the page layout can establish

A table can contain every number in an extraction and still have the wrong number in a particular cell. InkProof accepts explicit claims about local placement, checks them against visible ink and returns coordinates for review. It also checks whether a structured field repeats the cited transcript exactly. That last question has a different evidence source.

## Test on 37 published tables

The [ICDAR experiment](../benchmarks/results/structure/README.md) includes 1,198 numeric cells with independently annotated row and column addresses. The original boxes already carried enough information for both geometry-only controls to solve every clean association pair. Under asymmetric padding, the visual rules wrongly supported 151 incorrect row assignments. Inspect tight and overlapping boxes before relying on a relation. Of 37 complete deletions, the ink check located 33, with an alert on one control table. The gap rule located 36, with alerts on 14 complete tables.

## Example

Suppose the printed row label has ID `r7`, its Q3 heading has ID `q3` and a reported value has ID `rate`. To test the placement and the transcription separately, use two claims.

```python
from inkproof.layout import inspect_layout

words = [
    {"id": "r7", "text": "R7", "box": [12, 57, 49, 82]},
    {"id": "q3", "text": "Q3", "box": [154, 3, 194, 30]},
    {"id": "rate", "text": "146", "box": [145, 57, 200, 83]},
]
claims = [
    {"kind": "cell", "ids": ["rate", "r7", "q3"]},
    {"kind": "field", "ids": ["rate"], "value": "164"},
]
observations = inspect_layout(gray, words, claims)
```

Here `gray` is the page as a two-dimensional NumPy array of `uint8` values, black 0 and white 255. The counterexample uses illustrative coordinates. Use the actual word boxes for your page. A box `[x0, y0, x1, y1]` covers `gray[y0:y1, x0:x1]` measured from the upper left. The field comparison will flag the transposition independently of the image. Whether the ink actually reads 146 and whether that is a correct measurement are separate questions.

## Relation reference

Every relation names distinct, existing word IDs in the stated order. Supply a string ID and a string transcription for every word. An empty string is valid. Malformed claims, unknown IDs and invalid boxes raise `ValueError`. The first observations correspond one-to-one to the input claims.

| Kind | Ordered `ids` | Additional fields | Question |
| --- | --- | --- | --- |
| `order` | Two or more neighboring words | `"axis": "x"` (default) or `"y"` | Does ink progress left to right on a row, or down a column? |
| `cell` | Value, row anchor, column anchor | None | Is the value at this row and column? |
| `script` | Base, operand | `"position": "super"`, `"sub"` or `"baseline"` | Where does the operand sit relative to its base? |
| `link` | Two diagram nodes | None | Is there a visible straight dark stroke between these node boxes along the center line? |
| `field` | One or more source words | `"value": "…"` | Does the value exactly repeat the cited strings joined by one ASCII space? |

Use a `script` claim for the raised `−3` in a scientific exponent such as 10⁻³. Tight horizontal boxes must separate the base and exponent. Their vertical padding can differ. The check can detect a flattened exponent even when the extracted characters and the visible characters agree. It cannot determine whether the raised mark denotes exponentiation, a footnote or an isotope.

## Reading an observation

Each observation has `kind`, `status`, `ids`, `box`, `reason` and `evidence`. A `flag` points to a conflict worth inspecting. A `supported` result applies only to the relation asked about. An `abstain` result leaves the issue unresolved. None is a probability or an instruction to edit a value.

| `evidence.basis` | What the measurement uses | How to inspect it |
| --- | --- | --- |
| `ink_geometry` | Ink inside nominated regions | Compare `ink_boxes` to the source in ID order. A missing measurement appears as `null`. |
| `pixels` | The sampled connector corridor or ink coverage | Inspect the marked segment, blank box or unclaimed region. |
| `transcript` | Exact strings | Compare `value` with `transcription`. Two identical wrong strings will pass. |

The extractor supplies the regions. A wrong or oversized box can point at a different mark. For example, swapping a number and its box with another correctly aligned pair can leave a false association undetected if the anchors are also wrong. Check the original page before acting.

## Decision rules

The following cutoffs are engineering choices for upright dark printing on light paper. They have no interpretation as statistical guarantees.

- **Ink geometry.** Each crop receives a local Otsu threshold. The core spans the middle 96% of dark-pixel mass along each axis. A weak contrast difference below 36 gray levels, too little visible ink or an overwhelmingly dark crop prevents a measurement.
- **Order.** The check tests adjacent pairs only. A clear reversal is enough to flag a chain. A pair that overlaps heavily or leaves the nominated row or column remains unresolved. Index `i` in `reversed_pairs` or `unclear_pairs` refers to IDs `i` and `i+1`, starting at zero. This offers no global reading order across columns or scripts.
- **Cell.** Compare vertical centers to the row anchor. Across the column, use the closest alignment of left edges, centers or right edges. Evidence records absolute pixel offsets. A gap of at least a full text height between row centers or a clear separation from the column can trigger a flag. Intermediate offsets and potentially spanning headers can lead to abstention. Merged cells and multi-line entries need separate review.
- **Script.** Measure rise from the bottom of the base ink to the bottom of the operand ink, positive upward. Require a base at least eight pixels high and an adjacent operand. A superscript must rise at least 30% of the base height. A subscript must fall at least 16%. The center displacement and height ratio must agree as well. Descenders, tight clipping, skew and differences in font metrics can confound this approximation to a typographic baseline.
- **Link.** Supply boxes around the nodes, including their outlines. Sample the exposed corridor at the dominant pixel axis, compare its darkness with adjacent strips and record the longest gap. Support requires ink at 88% or more of the sampled positions with only short breaks. A clear path can contradict the claim. Clutter, partial strokes and strokes continuing beyond both nodes can prompt abstention. A curved edge, arrow direction and graph connectivity are outside this check.

## Looking for missing coverage

Set `coverage=True` only when the supplied words are intended to cover the page. A selected group of numeric cells leaves most of the surrounding page deliberately unclaimed.

Coverage adds observations for three kinds of concern.

- `blank` identifies a nonempty claim on essentially uniform light paper. Faint marks lead to abstention.
- `omission` identifies a supplied empty text box containing distinct ink. A mark can be decorative.
- `unclaimed` identifies a group of at least three glyph-sized components beyond all supplied boxes. It carries the cluster box and an empty ID list. The search estimates scale from the median measured ink height, masks long horizontal and vertical rules, pads the cited boxes and groups nearby components by midline. Without measured heights it uses 20 pixels. A dark page or dense residual foreground produces a page-wide abstention. It can miss a single sign, a small decimal, a touching word, or anything hidden inside an oversized word box. Ornaments and graphics can also produce clusters.

An empty coverage result gives no guarantee of completeness. Coverage scans the whole raster and uses more memory than local claims. Keep it off for a sparse extraction or an intentional set of excerpts.

## Reproduce the checks

From a development installation, run `python -m pytest -q tests/test_layout.py`. These fixtures exercise controlled relationships, source-pixel changes, ambiguous cases and input validation. They test the implementation and do not estimate its accuracy on unseen document families.

### Controlled sensitivity check

Run the following from the source checkout with development dependencies installed.

```sh
PYTHONPATH=src python tests/test_layout.py
```

The command prints JSON for a fixed development sweep. It places each of `2`, `-3` and `5` to the right of `10` in each bundled font file at base sizes 12, 18, 24 and 36 pixels. It separately renders raised, lowered and baseline placements at each size. Both word boxes have the same vertical coordinates. Each image receives all three competing placement claims. The `true` group contains the one claim matching the rendering instructions and the `false` group contains both alternatives.

This check varies Gaussian blur across 0, 0.6 and 1.5 pixels. The timing uses process CPU seconds inside `inspect_layout`, including evidence creation and excluding raster generation. The font files and settings are known during development. The three claims on each image are dependent. This exercise checks sensitivity to degradation on cleanly separated digits and does not model natural extraction errors, operator time or multi-line mathematics.
