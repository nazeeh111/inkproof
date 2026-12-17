# Apple Vision on fixed word boxes

Run the public development check from the repository root on macOS 14 or later with the Xcode command-line tools, Python 3.10 or later and Pillow.

```sh
python -B benchmarks/extractors/vision/run.py
```

The command builds the Objective-C worker, checks all 24 relay and 125 NICS development fields and logs coverage and request errors. It saves the complete development record under `benchmarks/extractors/vision/build/dev.jsonl`. A nonzero exit closes the gate. Missing hardware, an unsupported runtime or a timeout can prevent a run.

## Plan fixed before running on the released corpus

1. Require all 149 development requests to finish without errors and at least 94 of 125 NICS strings to contain a non-whitespace character. This checks coverage only. If the check fails, report the failure and leave Vision unscored.
2. After a pass, use the same source, runner image, framework and Pillow version. Project every released `benchmarks/corpus/pages.jsonl` row to IDs, image path, digest and word boxes with `coordinates.py`. Run `python -B benchmarks/extractors/vision/reader.py PATH_TO_BARE_JSONL` once. Each image must be under the manifest directory. Keep and hash the JSONL before joining references. Compare page IDs, image hashes, field IDs and order with the other fixed-box readers.
3. Use the exact input rectangle. Enlarge heights below 48 pixels to 48 using proportional bicubic interpolation and add ten white pixels on every side. Send each crop alone as a lossless PNG. Use CPU stages, Vision revision 3, accurate, en-US, no automatic language detection, no correction, no custom words, minimum text height zero. Join each observation’s top candidate left to right with no separators. Preserve native strings, normalized rectangles and candidate scores. Only a single observation has a field confidence. No thresholds or retries.
4. Report literal whole-field matches over every released corpus box, per-page and pooled, alongside the two existing readers. Count empty reads and request errors as misses and report their counts separately. Report paired wins and losses and the count where the new reader alone agrees with the reference. Abort the comparison on incomplete output or mismatched IDs or hashes. The released examples can support a retrospective comparison. They cannot establish a new held-out result.

## References

Apple documents [on-device processing and recognition levels](https://developer.apple.com/documentation/vision/recognizing-text-in-images), [request settings](https://developer.apple.com/documentation/vision/vnrecognizetextrequest), [compute devices](https://developer.apple.com/documentation/vision/vnrequest/supportedcomputestagedevices) and [candidate confidence](https://developer.apple.com/documentation/vision/vnrecognizedtext/confidence). The Objective-C declarations are in the SDK’s Vision headers `VNRecognizeTextRequest.h`, `VNRequest.h`, `VNRequestHandler.h` and `VNObservation.h`. The OS supplies the model. Its weights are unavailable for independent pinning.
