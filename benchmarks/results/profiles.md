# How much of the table improvement transferred?

[Follow-up plan](../FOLLOWUP.md) · [Prospective engineering results](engineering/) · [Full Linux comparison](../reproduction/profiles-linux.json)

The only prospective row here is engineering. The other three rows reuse published material after the table rules were designed. The higher average precision on the six original series cannot revise their frozen verdict.

## Ranking controlled discrepancies

| Panel | Fields | Original | Table | Without point checks | Without added digit checks | PP-OCRv6 |
|---|---:|---:|---:|---:|---:|---:|
| [Engineering](engineering/metrics.json) | 741 | .907 | .927 | .898 | .923 | .942 |
| [Original series](profile-primary/metrics.json) | 1,402 | .854 | .964 | .869 | .928 | .851 |
| [CORD](profile-receipts/metrics.json) | 924 | .763 | .776 | .777 | .777 | .930 |
| [Generated sheets](profile-sheets/metrics.json) | 2,160 | .849 | .828 | .849 | .816 | .990 |

Fields have identical boxes and controlled claims within each row. The table method uses pixels and nominated words only. PP uses signed confidence according to agreement with the submitted claim. Both ablations are measurements under the follow-up rules. Effects need not add. The two source families in the engineering panel did not meet the ranking target.

## Actual agreements

The two OCR readers must return the very same nonempty string. Each cell below is **true flags / shared errors**, followed by the number of false flags on the remaining agreements. High scores require both readers to reach .90.

| Panel | Shared readings | Table | High-scoring | Table, high-scoring |
|---|---:|---|---:|---|
| Engineering | 437 | 1 / 8, 0 false | 316 | 0 / 4, 0 false |
| Original series | 767 | 11 / 32, 0 false | 658 | 1 / 12, 0 false |
| CORD | 362 | 0 / 7, 2 false | 217 | 0 / 1, 2 false |
| Generated sheets | 1,734 | 0 / 4, 60 false | 1,360 | 0 / 1, 43 false |

A literal disagreement can be a space or a reference error. See the [second reading](reading-check/). On generated high-scoring agreements alone, the table profile suggested **11 wrong edits to clean fields**. Review suggestions against the pixels. There is no basis for auto-accepting them.

## Replication

The [manual workflow](../../.github/workflows/profiles.yml) refits each cohort with the published OCR captures. A [clean Linux run](https://github.com/nazeeh111/inkproof/actions/runs/50602949578) compared 73,178 method outputs with the Mac results. All non-score entries matched. Of those outputs 11,127 had a score difference of at most 0.0000051. Each comparison appears only once here, regardless of how many evaluation subsets use it. The image viewer smoke test ran in a separate job.
