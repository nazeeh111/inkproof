# LOCUS and InkProof on the same 924 Tesseract claims

On 100 CORD receipts, the published LOCUS ensemble ranked literal errors higher than InkProof’s original visual verifier. Average precision for errors was **0.997 for LOCUS and 0.801 for InkProof**. The claims, reference words and receipt identities match. The crops and the context available to each method differ, so this comparison cannot tell us how much of the gap comes from the verifier itself.

[Dubey and Saxena](https://irojournals.com/iroiip/article/view/2484) released the [scores and OCR claims](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/tree/c0965b84048204a10807c712221c25f4fe1a1989). We matched them to the [existing amount and count selection](../receipts/SELECTION.md) and ran InkProof on those claims. Of 924 submissions, **443 were wrong**, including 43 blanks. InkProof abstained on 572 claims, including 346 errors. The rankings include them all.

| Error ranking | Average precision | AUROC | Errors found at 10% review | Review needed for 80% recall |
| --- | ---: | ---: | ---: | ---: |
| LOCUS ensemble | 0.9967 | 0.9962 | 20.86% | 38.35% |
| PARSeq agreement weighted by confidence | 0.9950 | 0.9954 | 20.86% | 38.68% |
| Numeric syntax alone | 0.8273 | 0.8341 | 20.86% | 59.04% |
| InkProof `verify()` | 0.8006 | 0.8201 | 19.95% | 53.56% |
| Low Tesseract confidence | 0.7992 | 0.8196 | 20.18% | 54.32% |

Average precision uses whole score ties. Workload fractions split a boundary tie uniformly. With 443 errors, even a perfect ranking can recover only 20.86% at 10% review. InkProof minus LOCUS was −0.1962 in average precision. A paired bootstrap over receipts gave a 95% percentile interval of −0.2573 to −0.1422 across 4,000 draws. This describes variation within this receipt sample.

**When the claim looks like a number.** The reference selection requires numeric spelling, so all 296 claims outside that grammar are errors by construction. Of the 628 claims that pass, 147 are wrong. Average precision on that subset is 0.9864 for LOCUS, 0.9816 for PARSeq, 0.7195 for InkProof and 0.4729 for Tesseract confidence. Syntax alone ties every word at the same score, yielding 0.2341. [All results](result.json) include the original-size and resized subsets separately.

## Which words match?

The [published CORD split](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/data/CORD/splits.jsonl) identifies each word by its position after shuffling. The [extractor](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/extract_crops.py#L10-L75) advances one random generator through the **entire** training pool before shuffling the test split. The authors replay both shuffles to [recover document IDs](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/recover_docs.py#L31-L62). Using only the 8,000 retained training IDs in that first shuffle changed 2,353 of 2,356 test assignments in a control run.

We counted 19,367 training words and 2,186 validation words in [Zhangjin Xu’s copy of the CORD v2 annotations](https://github.com/ZhangjinXu24/Uncertainty-Aware-Document-AI/tree/2a14813caddeaf972b5c5d1d99c54b2b5787fef1/data/CORD). All 100 test records agreed with the parsed annotations in the [Nextia archive](https://github.com/Nextia-Intelligence/nextia-learning-labs/blob/efb3a7c9e2c79c07b45e72cf06ccad16525e5308/C13/read-real-receipts/dataset.md). The [original publisher](https://github.com/clovaai/cord/blob/327310ce58c1623255821d062b3a759ff3789e3c/README.md) documents CORD v2 and its annotation structure. See the [data credits and modifications](../receipts/NOTICE.md).

The replay joins by image, line and word position. All 924 source quadrilaterals matched. We recorded the join digest and analysis choices in a [local plan](PLAN.md) before examining the stored predictions. After the join, all 2,356 [whitespace-normalized comparisons](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/common.py#L24-L41) agreed with the stored correctness labels. So did all 924 literal comparisons. For the full split we also recover the published AUROC of 0.993 for LOCUS, 0.986 for PARSeq and 0.892 for Tesseract confidence. The stored labels give a consistency check on the replay. They cannot distinguish every possible swap of two correctly read words.

## Different visual evidence

The [Tesseract 5 claims](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/ocr_hyp.py#L23-L35) come from the LOCUS run with single-line segmentation and a minimum input height of 32 pixels. LOCUS and PARSeq see individual word crops at source resolution with two pixels of extra context around the axis-aligned envelope, clipped at page edges. We use the [released five-network ensemble and graded PARSeq rule](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/revision_analysis.py#L14-L37), without rerunning the neural models.

InkProof sees the [masked grayscale receipts](../receipts/README.md) and unpadded boxes. It can adapt to nearby fields on the page. The underlying photographs passed through JPEG compression and 17 were also resized. The original `verify()` function receives just the page, boxes, IDs and claims. It ranks by raw review score. No confidence, role, reference text or competing OCR reading is passed to it.

The [authors](https://irojournals.com/iroiip/article/download/2484/2291/4330#page=9) consulted CORD during development and adapted each network on 25 labeled words per class. Their [sensitivity check](https://irojournals.com/iroiip/article/download/2484/2291/4330#page=29) concerns the full set of words. InkProof has also studied these receipts previously. This diagnostic measures rankings under those specific conditions. It does not test calibration, deployment error rates or performance on new domains.

## Could training overlap explain the result?

Our [post hoc check](SENSITIVITY.md) looks for possible overlap using original image dimensions and all four word corners. Against the 8,000 training words retained by LOCUS, 79 test words share that geometry. They include 39 selected fields. The authors’ [audit code](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/revision_analysis.py#L248-L263) counted [79 distinct crop file hashes](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/results/rev_analysis.json#L899-L904) shared across splits. Equal counts do not establish that both checks flag the same words.

We removed **whole receipts** when any word matched, even outside the selected categories. The second check also includes possible matches to training and validation words outside the authors’ cap. Both checks use the original scores. They cannot rule out other overlap.

| Exclusion based on | Receipts left | Words left | Errors left | LOCUS AP | PARSeq AP | InkProof AP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8,000 training words | 91 | 814 | 382 | 0.9962 | 0.9939 | 0.8024 |
| 21,553 training and validation words | 88 | 789 | 373 | 0.9961 | 0.9937 | 0.7977 |

## Reproduce

From the repository root with its Python dependencies installed, save these five public inputs in a scratch directory. This comparison runs offline after the downloads. It needs neither the original recognizers nor any model weights.

```sh
set -eu
mkdir -p runs
inputs=$(mktemp -d runs/locus.XXXXXXXX)
locus=https://raw.githubusercontent.com/Shikhar2004-prog/LOCUS-OCR-Verification/c0965b84048204a10807c712221c25f4fe1a1989
for file in data/CORD/splits.jsonl data/CORD/hyp_tess.jsonl results/reocr_CORD.json results/preds_CORD.npy
do
  curl --fail --location --output "$inputs/${file##*/}" "$locus/$file"
done
curl --fail --location --output "$inputs/annotations.zip" \
  https://codeload.github.com/ZhangjinXu24/Uncertainty-Aware-Document-AI/zip/2a14813caddeaf972b5c5d1d99c54b2b5787fef1

export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
PYTHONPATH=src python -m benchmarks.locus.compare "$inputs" > "$inputs/result.json"
diff -u benchmarks/locus/result.json "$inputs/result.json"
```

[The script](compare.py) pins the original InkProof freeze, receipt evidence, analysis plan and LOCUS artifacts by SHA-256. Each annotation digest covers the CORD JSON members for one split concatenated in image order. GitHub can regenerate ZIP metadata. Only the CORD JSON members are read. The NumPy file contains a pickle. The script checks its digest and inspects byte blocks without executing the pickle. It interprets the correctness vector as 2,356 little-endian 64-bit integers and the five score rows as little-endian 32-bit floats. It writes only aggregate statistics.

On Apple silicon with CPython 3.12.13, NumPy 2.5.5, SciPy 1.18.1, Pillow 13.0.0 and OpenCV 5.1.0, repeated runs gave identical rankings and intervals. The first attempt to aggregate the data stopped because the shared bootstrap function also expects each finding’s status. We passed the original status through to the function and repeated the run. The scoring rule, inputs and analysis plan stayed fixed.
