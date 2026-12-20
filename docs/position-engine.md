# Decimal positions in the offline viewer

`src/inkproof/web/position_engine.js` works on a single row-major grayscale
crop. It needs the number of digits and the expected vertical position of
the point. It reads no OCR text. A unique result says which position is
possible under the chosen assumptions. Digit identities, page provenance
and transcription accuracy remain open.

Load the script before the caller or obtain the same object with
`require('./src/inkproof/web/position_engine.js')` in Node.

```js
async function inspect(gray, width, height, digits) {
  const levels = PositionEngine.band(gray);
  if (levels === null) return null;
  const result = PositionEngine.solve(gray, width, height, digits, {
    style: 'raised', levels, budget: 2, drift: 1
  });
  return PositionEngine.receipt(result);
}
```

## Inputs and results

- Supply one `Uint8Array` or `Uint8ClampedArray` sample per pixel, in rows
  from top to bottom. The browser accepts 1–256 columns, 1–128 rows and
  1–12 digits. These limits are narrower than the Python limits.
- The default style is `baseline`. The other choice is `raised`. The browser
  defaults to a budget of 2 certain-pixel disagreements. Python defaults to 1.
  Both allow an integer budget from 0 through 32,768.
- `levels: [a, b]` fixes two ordered bytes. Samples at or below `a` count as
  certain ink and samples at or above `b` count as certain paper.
  Omitting levels or passing `null` uses `PositionEngine.contrast(gray)`,
  including the Python rule for nearly binary images. `PositionEngine.band(gray)`
  implements the separate `tonal_band` percentile rule. Check for `null`
  before passing its result if the percentile rule is required.
- Omit `drift` or set it to `null` for independent choices in the gray band.
  Integer drift `g` from 0 through 127 selects the shared-exposure model.
  Even zero selects this model. The common cutoff runs from `a + g` through
  `b - 1 - g`, inclusive. Each pixel may shift the cutoff by up to `g`.
  The range must be nonempty. For a registered crop the range length times
  `width ** 2 * (height + digits)` may be at most 300,000,000.
- Slot `-1` means no point, `0` means a leading point and `j` means a point
  after `j` digits. The final slot is `digits - 1`. A distance of `null`
  denotes an impossible placement. Read `compatible` for the complete set
  within budget. An empty set and multiple choices both cause abstention.

`solve` returns synchronously. It includes the source bytes in base64,
half-open column spans and a base64 mask for each finite distance. Read
mask bits in row order from the most significant bit of each byte, with
zero padding at the end. The shared-exposure result also includes each
attaining cutoff and the interval cover. A sparse separation proof may be
present when a unique point follows from the independent choices alone.

`await PositionEngine.receipt(result)` adds the SHA-256 digest of the
embedded crop using Web Crypto. The host must supply `crypto.subtle` for
export. The digest binds the crop bytes only. A `low_contrast` abstention
has no levels and cannot be independently certified by the v1 checkers.
Keep its export disabled unless the user supplies explicit levels.

## Verification

Save the exported object as JSON. Obtain `crop.raw` independently as
headerless row-major gray8 bytes. Use the checker matching the schema.
Include `--tonal-band` only when the percentile rule is required.

```sh
python -I -S tools/check_positions.py fixed.json --crop crop.raw
python -I -S tools/check_exposure.py shared.json --crop crop.raw --tonal-band
```

The browser solver maximizes edits saved relative to an all-paper crop.
A histogram of each body row's rightmost possible sample gives the number
of missing rows for all digit spans. A single added sample can repair a
missing row and column together. For each digit count the earliest optimal
start moves only to the right as a run's end advances. For a later start,
the extra missing rows can only disappear. The difference in empty columns
stays fixed, and an earlier start switches from row repairs to column
repairs first. This lets the solver bound the search on each side of a
midpoint. The checkers recompute the minima with a separate recurrence.

With InkProof installed and Node available, run the complete comparison
on the shipped Aberdeen, Birr, Wells and relay crops or run the test suite.
The comparison executes the inline script in a Node VM with browser APIs.

```sh
python -m tools.check_position_web
python -m pytest tests/test_position_engine.py
```

## The edge of the crop

[Compare original and wider crops](https://nazeeh111.github.io/inkproof/#aperture). Select **Widen crop** to include up to half the crop height on each side, limited by the page and the 256-pixel test width. The gray bands outside the original view hold its display scale fixed. Neither band enters the original calculation. The browser verifies the center samples before using more of a local image. It recomputes every placement from the active rectangle. Restore the original to return to the initial pixels without discarding your chosen settings.

The three historical examples compare recorded PP-OCRv6 greedy readings and mean glyph scores from the [600-field investigation](../benchmarks/results/attribution/wider/). The letters in the reader output have no effect on the placement test. For these examples the initial digit count comes from the external reference. Squares stand for unverified digits. The cases were chosen after seeing results. The browser never runs a recognition model on a private image.

The **Export test** button records only the active rectangle, its source coordinates and the current assumptions. Export each view separately to compare them later. On user images the crop and file stay in the browser.
