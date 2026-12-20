# Paired historical field study

The blinded input consists of one opaque ID per line in `order.txt` and one corresponding native PNG in `views/`. Pass one image at a time to a verifier, withholding its ID and everything else in this directory. The image is 80 × 44 RGBA. The region [12, 6, 68, 38) is an uninterrupted 56 × 32 source crop. All remaining pixels are opaque white. The file has no text or camera metadata. The caller alone should retain output association with the opaque ID. Never use the paired identities to re-rank a prediction.

For the separate control conditioned on the printed digits, `digits.jsonl` contains only the opaque ID and a three-character ASCII digit string, one row per ordered view. It is a reference-derived input. Keep this stream separate from any image-only call. The two possible literal forms use U+00B7 before the first digit or after the second. A missing initial digit stays missing.

The selection and matching commitments preceded target decoding. The complete registration and both independently shuffled reader sheet sets were committed before either visual reading. The two shuffled visual readings from the same model family were separately committed before comparison. Source identification and reuse are documented in [PROVENANCE.md](PROVENANCE.md). Further reading of that file or the sampling contract is unnecessary during a blinded evaluation.

## Offline verification

From this study directory, run the following after the evaluation is locked.

```sh
python3 -B audit.py --post-freeze-summary
```

The general equivalent is `python3 -B audit.py` with NumPy 2.3.5 and Pillow 13.0.0. Without the summary option the checks print no test counts or values. The command is read-only. It checks each commitment and the original PNGs, regenerates registration, tests disjointness and complete sampling, verifies the actual pixels on every anonymous sheet, checks both reference locks and every screen decision, verifies matching and the maximum possible count of exact-width pairs, independently reconstructs the blinded views from raw RGBA bytes and verifies the view order and digit strings.

## Opening after blinded calls

The answer key `sealed/key.jsonl` contains the opaque ID, literal text, original position, original spread box and measured ink extent for every paired field. The pair map in `sealed/pairs.jsonl` references those same IDs. The `leading` and `internal` keys identify the two members. Width and height differences are absolute pixel counts. Page numbers are printed page numbers. Numbered source columns include unselected intervening extrema in the printed order and omit the day label.

The candidate-level record, including all exclusions, is `sealed/all-readings.jsonl`. Each registered candidate has a source position. Candidates passing geometry were shown in the same crop with independent permutations, and retain their literal readings plus any flags. The six checksum files in the study root are bound by their digests in `audit.py`. The random-order seeds, ID maps, matching edges and answer records under `sealed/` must stay separate from the verifier.

The score should show all matched pairs and the locked subset with exactly equal measured ink width. Preserve both members as a unit. A correct individual answer on one side need not mean the system distinguishes the pair. Actual ink width can vary even with a fixed image size. Source paper color and brightness can reflect location. The exact-width subset controls one specific adaptive foreground measurement. It does not erase all cues from the original printing. This study conditions on paired legible values. Treat the volume and station as one source and preserve page clustering.

## Reconstructing the artifacts

All scripts use relative paths from this directory. `fetch.py` verifies the two original source images against the precommitted Git objects and checks the manifest. `sheets.py` produces the registration and display sheets. `seal.py first` and `seal.py second` preserve the two sets of readings. The original second reader used `shasum -a 256 second-readings/s*.txt` to generate the same file listing. `seal.py adjudicate` joins the two committed readings and `export.py` writes the blinded bundle and sealed lookup tables. Existing checked files must match exactly on a replay. Keep the original sheets as the canonical visual record, since fonts or PNG encoders can vary across installations. No OCR or numeric verifier is used by these preparation scripts.
