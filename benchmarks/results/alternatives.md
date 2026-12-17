# Further alternatives after inspection

A [post hoc check](../weakest.py) asks whether a number grammar or the weakest PP-OCR character already signals a discrepancy. The grammar is the same literal regular expression used to select reference fields. The weakest-character rule checks if any emitted PP score is below .90. It has no opportunity to score a completely omitted glyph. A third comparison masks each printed digit as # and ranks the agreement by how rarely that pattern occurs among other agreements on its page. These signals were tested after observing the disagreements and should not be treated as prespecified.

On the 658 primary high-score agreements, a grammar check flags 11 cases, all differing literally from the catalog. The weakest-character rule flags 17 cases, ten differing from the catalog. Only **one** discrepant high-score claim passes the grammar. Both later readers gave the same digits as the OCR engines for that ambiguous image. [Full results and sensitivity to the minimum character score](weakest.json)

See the [independent replication](../reproduction/FINDINGS.md) for byte-equal second local runs of all cohorts and numerical differences on a [separate Linux run](../reproduction/linux.json).
