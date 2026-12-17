# What changes with a third reader?

Apple Vision read 793 of 1,402 primary fields exactly. It alone matched five. Its development run got the [two selected relay delays](../../../examples/) right, including the faint point missed by PP-OCRv6 and Tesseract. On a real [January 1873 table](../../../examples/birr/) all three missed a raised point. The [1922 dash](../../../examples/aberdeen/) also fooled all three.

These are fixed-box recognition comparisons on already released pages. The [development gate and scoring plan](../../extractors/vision/README.md) were [published before the Vision evaluation](https://github.com/nazeeh111/inkproof/commit/41d6d5f759ce7056c5e62a12098aa181f6db1cf2). This is **retrospective**. These examples are selected, all three engines see the same pixels, and a high native score is neither comparable across systems nor a calibrated probability of correctness.

## Literal matches

| Reader | Correct | Empty | Only correct reader |
| --- | ---: | ---: | ---: |
| PP-OCRv6 small | 1,017 | 0 | 187 |
| Apple Vision | 793 | 89 | 5 |
| Tesseract | 741 | 0 | 3 |

Every empty result counts as a miss. No request errors occurred on the hosted run. The 149 development requests included all 24 relay fields and 109 nonempty results among 125 NICS fields. The minimum was 94. [Full scores and paired outcomes](metrics.json) · [Development reads](dev.jsonl) · [Primary reads](primary.jsonl)

## When readers agree

We joined the unchanged outputs to the [table profile ledger](../profile-primary/fields.jsonl) **after** seeing performance. A field enters an agreement row only if all named systems produced exactly the same nonempty text. The high subset requires a native score ≥.90 from every named reader. Vision has no single field score when it returns multiple observations. Such cases never enter a high subset. Rows overlap and cannot be added.

| Agreement | Fields | Literal discrepancies | Discrepancies ignoring spaces | Original true / false flags | Table true / false flags | Exact alternatives on table hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PP + Tesseract | 767 | 32 | 20 | 3 / 3 | 11 / 0 | 11 |
| PP + Vision | 841 | 56 | 42 | 2 / 3 | 22 / 0 | 21 |
| Tesseract + Vision | 746 | 53 | 27 | 8 / 2 | 16 / 0 | 16 |
| All three | 705 | 15 | 7 | 1 / 2 | 5 / 0 | 5 |
| PP + Tesseract, high | 658 | 12 | 2 | 0 / 3 | 1 / 0 | 1 |
| PP + Vision, high | 691 | 22 | 19 | 1 / 2 | 13 / 0 | 12 |
| Tesseract + Vision, high | 596 | 8 | 3 | 1 / 2 | 1 / 0 | 1 |
| All three, high | 592 | 4 | 2 | 0 / 2 | 1 / 0 | 1 |

The flag counts always use **literal** labels. The space column is a sensitivity check removing U+0020. The last column checks a displayed alternative, even when the engine withholds a suggested edit. The table profile made no edit suggestions in these intersections. It supported one shared discrepancy on the all-three track. The profile uses PP claims on the full page when PP is part of an intersection, and Tesseract claims otherwise. Only the analyst uses votes and scores. No additional inference with Vision claims is implied.

The 13 high PP + Vision hits came from just two publication series. Twelve came from the 1873 tables. On `quarter-18-r11c08`, the shared reading was `276`, the reference `·276`, and the alternative **−276** (literal ASCII hyphen). This would change a missing point into a sign error. A format or range check may already catch some of these. On the high three-way subset two discrepancies were solely spaces, another was [a disputed census digit](../reading-check/), and the only hit was the Aberdeen field used in developing the table model. These data do not establish general superiority over recognition, rules or consensus.

## Recheck

The [hosted run](https://github.com/nazeeh111/inkproof/actions/runs/50054133472/job/154307861730) used macOS 15.8.3 (24H241), Vision 8.0.92, revision 3, and Pillow 13.0.0. The engine ran with CPU stages and no language correction. A local macOS attempt failed to execute the native requests. Only the successful hosted measurements are scored. Apple's weights and the runner image are not frozen by a revision number. The original records are retained byte for byte so scoring can be repeated without a Mac. The [worker](../../extractors/vision/) and [workflow](../../../.github/workflows/vision.yml) support a fresh capture on compatible hardware.

From the repository root, with Python 3.10 or later and no third-party packages, run the following.

~~~sh
out=benchmarks/results/vision
python -BS benchmarks/extractors/vision/evaluate.py "$out/primary.jsonl" \
  --dev "$out/dev.jsonl" \
  --expected-sha256 9e408d9c592f35c6b0c4765084ee17aad3af7ccd9651d222018f0e5d67871be8 > metrics.check.json
python -BS -m benchmarks.extractors.vision.agreements > agreements.check.json
python -BS -c 'import json,sys, pathlib as p
for stem in ("metrics","agreements"):
    load=lambda path:json.loads(p.Path(path).read_bytes())
    if load(stem+".check.json")!=load(sys.argv[1]+"/"+stem+".json"):
        raise SystemExit(stem+" differs")
    print(stem,"matches")' "$out"
~~~

[All discrepancy IDs, literal claims, confidence values, decisions and input hashes](agreements.json)
