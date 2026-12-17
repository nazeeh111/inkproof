# Fort William pressure tables

This rule was fixed before opening any selected scan or reading any monthly reference CSV. I inspected one excluded January 1898 image for layout, plus source metadata, attribution, the conversion script and the study's account of volunteer keying. No OCR or verifier output was used for selection.

Use Philip Brohan's *Fort William pressures* release at commit `168a8d56cac059a52bdac83ae801d8aa99b3326f`. Select the six complete calendar years, 1898 through 1903. Take successive even months in chronological order, one from each year. On each page take a contiguous 10-day by 10-hour rectangle. Cycle through three day bands on each side of the page. Exclude means, the day and hour labels, and the central part of the page. Day and hour indices start at one. Hour 24 is the printed midnight column.

| Month | Days inclusive | Hour columns inclusive |
| --- | --- | --- |
| 1898-02 | 1–10 | 1–10 |
| 1899-04 | 11–20 | 1–10 |
| 1900-06 | 21–30 | 1–10 |
| 1901-08 | 1–10 | 15–24 |
| 1902-10 | 11–20 | 15–24 |
| 1903-12 | 21–30 | 15–24 |

Keep an audit record for all 600 candidates. Do not replace difficult examples. Use the original JPEG coordinates, with a grayscale conversion only. Suppress adjacent columns, ruling lines and neighboring rows by drawing boxes in the source grid. Preserve the entire printed value. A separate enlarged display may be used for inspection. The reader may see page layout but must not see the external measurements, monthly reference values or any automated predictions before completing all visual readings. Keep the visual readings fixed before comparison.

Record literal visible text. Use U+00B7 for a raised point and U+002E for a low point. Keep all visible zeros. Never supply the figure intentionally omitted by the printer, restore a missing mark or correct a suspected misprint. Append `!` if any digit, mark, crop edge or foreign ink is in doubt. Record `?` for unreadable entries. Exclude both kinds of uncertainty, nonnumeric slots and all mismatches. The external CSV encodes decimals with U+002E. Only for comparison with it, replace a visual U+00B7 by U+002E. Require exact string agreement after that single mapping. Do not use numeric tolerances, vote, or revise either source to resolve a disagreement. The visual record supplies the mark height. The independent numeric comparison cannot by itself verify the mark height.

This sample is one publication family. Adjacent readings within it are dependent. The screen creates a subset with legible, consistent values. The sample has no random or population interpretation.
