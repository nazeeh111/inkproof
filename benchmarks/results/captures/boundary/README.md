# Fort William input binding

The original [source photographs](../../../pressure/) and each of the [18 generated sheets](sheets/) were read separately by [PP-OCRv6 small](ppocr.jsonl) and [Tesseract](tesseract.jsonl). The logs keep every native string, score, empty read and timing. Each adapter processed 2,030 supplied rectangles. No agreement filtering occurred at capture. See the [plan](../../../boundary/PLAN.md) and [recognizer code](../../../extractors/).

The three generated sheets per month are controlled interventions on a subset of real numeric fields. They are **artificial**. Both controls keep every field’s ink histogram. Point has an attenuated leading point, Halo moves the same gray samples to the digits, and Dust moves the point upward. They include public sector information under [Open Government Licence v2.0](../../../pressure/NOTICE.md). Credit Philip Brohan, the Met Office, Ed Hawkins, the University of Reading and Weather Rescue volunteers.

## Replay issue

The first [Linux replay](https://github.com/nazeeh111/inkproof/actions/runs/50069235823/job/154360075441) stopped at the binding between generated PNGs and captured OCR. The collector requires the PNG file hash in both recognition logs. Encoders can write different compressed bytes for identical source pixels. The exact files here were archived from the recognition inputs and checked against both captures.

The [portable runner](../../../reproduction/bound_images.py) runs the original frozen generator. It first checks the entire site key including the sampling order, Otsu thresholds, crop geometry and exclusions. Both reader logs must agree about the PNG byte hashes and page order. For each generated sheet it compares mode, dimensions and **every grayscale byte** against the corresponding published file before using the archived encoding. A one-level difference in one sample aborts the run. The complete coordinate file must still match its original hash. This is an adjustment to the reproduction harness after opening. No frozen method, data-generating rule, score or eligibility condition changed.

From the checkout root, use a fresh output folder.

~~~sh
python -m benchmarks.reproduction.transfer boundary runs/transfer
python -m unittest benchmarks.reproduction.test_bound_images
~~~

See `runs/transfer/sheets/encoding.json` for all differing encodings and the checked luminance hashes. The [independent standard-library replay](../../../reproduction/boundary.py) reconstructs all sites directly from the six original PNGs, checks the original PNG-to-raster commitments and recomputes the metrics.
