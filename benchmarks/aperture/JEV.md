# A single Jev score for the original reading

[Adapter](judge.py) · [Tests](test_judge.py) · [Manual workflow](../../.github/workflows/aperture-jev.yml) · [Frozen Jev implementation](../jev/)

For each field, ask OpenBMB MiniCPM-OCR Jev to compare the original PP-OCRv6 string with the same pixels that produced it. A low class-1 consistency score ranks a claim earlier for inspection. The score does not measure factual correctness or authorize replacing the text. If a digit lies entirely outside the original crop, this comparator has no way to see it. Account separately for methods that use additional pixels and for methods that ask PP to judge its own output.

## Inputs

Use only the 600 development fields or the 3,360 fields in the TextLine arm. Each decompressed [reader capture](predict.py) must retain the two PP directories side by side, named `development-pp-0` and `development-pp-1` or `line-pp-0` and `line-pp-1`. Each contains `predictions.jsonl` and `runtime.json`. Other engines and all four wider views are excluded from the query.

1. Rebuild the blind roster and verify the input digest and PNG bytes. Verify both PP shard digests against their runtime records, the model digest and the portable integer resize setting. Interleave the shards in original roster order, even positions first.
2. For each ID take the native grayscale `inner` crop, with half-open bounds relative to the context, from the wider PNG. Check the box, pixel hash, dimensions and order against both the row and its original view.
3. Use exactly `views.original.greedy.text.strip()`. Preserve internal spaces, separators, case, unusual characters and leading zeros. Stop on nonprintable characters left after stripping, or more than 512 characters. Retain an empty claim with `status=empty` and `prob_1=null`. It does not invoke the model and is not evidence for a zero score. Report empty counts and coverage when comparing ranks.
4. Commit to a manifest with one row per field. The row records the index, ID, rectangle, size, source hashes, stripped claim and query digest. The query representation uses the existing [RGB serializer](../jev/project.py) with one text, or no texts for an empty claim. The model receives only an RGB PNG of the original crop, the literal string and its Tinos rendering. No other candidate, OCR confidence, page position, context, target or annotation enters the request.

The frozen adapter's input validator required two to four distinct candidates and a maximum of 4,096 pixels. Here 464 of 600 development crops exceed that area. The new wrapper checks native dimensions up to 4,096 by 512 pixels and passes one claim at a time. It preserves the [original engine](../jev/engine.py), model, projector, Tinos at 48 pixels with four-pixel margins, CPU settings, warmup, three official probe tolerances, response validation and notice encoding. A `placeholder` flag marks a character whose isolated glyph mask equals Tinos's missing-glyph mask. This heuristic warning keeps the original rendering and score. It cannot diagnose every shaping problem.

## Rebuild the development projection

Run from the repository root. Use Python 3.12 and Pillow 13.0.0. Set `RAW` to the parent directory of the two PP captures. Choose a new output path. A preflight checks each render without starting a model.

```sh
J=benchmarks/aperture/judge.py
PANEL=development
RAW=runs/paired-development
INPUT=runs/rebuilt-jev-development
python -B benchmarks/aperture/test_judge.py -v
python -B "$J" --panel "$PANEL" project --claims "$RAW" --out "$INPUT"
LOCK=8320617685705dbfa35d3af7b5b76a3d4726e66c1e9b0cfdacb7051af201c589
python -B "$J" --panel "$PANEL" verify --projection "$INPUT" --lock "$LOCK" --render
```

Each projection has two files. `claims.jsonl` uses one compact JSON object per line, lexicographically sorted keys, ASCII escapes and LF terminators. `lock.json` is one line with both PP shard digests, blind roster digest, row count, empty count, panel and manifest digest. The manually supplied lock value is the SHA-256 of the exact bytes of that file, including its newline. Rebuilding from the PP shards verifies the text projection. The worker checks the locked texts and their pixel bindings without reopening the shards. Hashes detect changes but cannot prove who made a prediction or when.

The [development projection](../results/aperture/jev/development/input/) from [reader run 50665108423](https://github.com/nazeeh111/inkproof/actions/runs/50665108423) has 600 claims, no empty strings and no font warnings. The manifest digest is `b63014b69fd723cda7592cb0acf78e401523617e52c2ab5091d03402e24bb608`. The ordered digest of the native RGB queries, each in the same JSON encoding with an LF terminator, is `9f5eaf25104d4c5bca8bd303d9ba6fc175bc0c079c5b5000b8a0fe8c8b7309fd`. Those checks concern input preparation. They supply no classifier verdicts.

For a first TextLine projection substitute `PANEL=line` and set `RAW` to the matching two-shard directory. Both `benchmarks/gazette-lines/blind/` and `benchmarks/gazette-lines/BLIND.sha256` must already be present. Save `claims.jsonl` and `lock.json` under `benchmarks/results/aperture/jev/line/input/`. Record the printed lock independently before dispatching. Rebuilds use a fresh directory and must reproduce the published lock. Use the release commit with the matching `predict.py` and frozen Jev adapter.

## Score and recover

Projection and recovery need no weights. The manual workflow’s sparse checkout omits the answer keys and the wider prediction ledgers. It checks the published projection before any model download. Dispatch it with the appropriate `PANEL` and `LOCK` from a public checkout, or use **Run workflow** in GitHub Actions.

```sh
gh workflow run aperture-jev.yml --ref main -f panel="$PANEL" -f lock="$LOCK" -f start=0 -f count=0
```

Both zeroes request the entire panel. Development uses one CPU runner. TextLine uses six 560-field slices, at most three concurrently. Each runner uses four threads and fetches about 4.47 GB of pinned model assets. At the earlier [primary study's](../results/jev/) 8.06 seconds per candidate the estimates are about 81 minutes for development and 75 minutes per TextLine slice, around 151 minutes across two equally fast waves, plus startup and queues. These are planning estimates. Each scoring process has a 170-minute soft limit and the entire worker job has a 215-minute timeout. A worker that refuses a probe or returns an invalid response cannot contribute that score.

Each worker saves `notices.txt` and emits the same checksummed JEV1 records as job annotations. Blocks contain at most 48 fields. An orderly interruption saves the completed part of a block. A hard kill can lose the current unsaved block. Successful jobs also save `runtime.json` with timings and resource use. Retrieve the artifacts before the 14-day expiration and retain the source notice files with the results.

```sh
gh run download "$RUN_ID" --pattern "aperture-jev-$PANEL-*" --dir runs/receipts
python -B "$J" --panel "$PANEL" recover --lock "$LOCK" --partial runs/receipts/*/notices.txt
```

Recover only one copy of each block. If a range is missing, first verify the already preserved slices. Retry just the missing zero-based half-open interval using `start` and `count`, splitting any gap longer than 600 fields. Use the same implementation and lock, preserve both run IDs, and never rescore a field to pick a preferred output. Duplicate coordinates, mismatched code or inputs, damaged notices and incomplete panels prevent export.

```sh
python -B "$J" --panel "$PANEL" recover --lock "$LOCK" --out runs/jev-final runs/receipts/*/notices.txt
```

The ordered `results.jsonl` includes each ID, original text, original pixel digest, query digest, score or empty status, font warning, block digest, run, attempt and commit. `receipt.json` binds the complete ledger and preserves each block's timing, probe scores and implementation identity. Verify the total, coverage and per-field joins before opening a reference key. The [local Jev setup](../jev/README.md) uses the same assets and server. A local Linux x86-64 replay can use `judge.py --panel line score` with `--assets`, `--lock`, `--start`, `--count` and a fresh `--out` for each slice reported by `judge.py --panel line plan`.
