# InkProof numeric fields · real documents v1

The held-out set contains **1,402 localized numeric fields on 12 pages from six publication series**. There are 919 fields from historical scans and 483 from rasterized, born-digital reports. A separate development page has 125 fields. No network access is needed to evaluate the distributed images.

A useful test of scope appears on [page 25 of the 1922 yearbook](images/observatory-25.png). The note at the foot of the page says to suppress the leading one for pressures above 1,000 mb, with an exception for monthly means. Field `observatory-25-r08c07`, at `[865, 2307, 944, 2333]`, reads **012·3**. A table parser may derive 1012.3 mb from that reading. The extra digit belongs in a separate interpreted value. It would be a transcription error to put it in the literal field.

## Files

- [pages.jsonl](pages.jsonl) contains **only the test split**. [dev.jsonl](dev.jsonl) contains the development split. Each UTF-8 line describes one page. Each word has a stable ID, literal text, a bounding box, and one-based row and column indices within the selected block. Rows continue across blocks on a page. Excluded positions keep their original indices, so gaps are expected.
- [manifest.json](manifest.json) pins all nine original files by URL, size and SHA-256. Each page has an image hash, a digest of raw grayscale pixels in row-major order, dimensions and source mapping. `page` is one-based. `source_rect` places a page back in a two-page spread. PDF regions use points from the upper left. Divide raster coordinates by `scale` to recover PDF points on born-digital pages. For the Census pages the image fills the PDF page and each pixel spans 0.24 points.
- [annotations.tsv](annotations.tsv) records **all 1,568 candidate fields**, including both scan readings, blind sheet and slot, review flags, and the 41 exclusions. Treat it as a private answer key during an experiment. Avoid opening it in a tool that may coerce strings into numbers.
- All boxes are `[x0, y0, x1, y1)` in the distributed PNG, with the origin at the upper left and the right and bottom edges excluded. Each page contains more than the selected fields. **Unlabeled content is out of scope.** A missing annotation is neither an omission nor a verified blank.

Literal comparison preserves leading zeros, thousands separators, decimal precision and visibly raised points (transcribed as U+00B7). One low decimal point in the older weather report remains U+002E. On the 454 fields with a raised point, `normalized_text` offers the one additional convention of replacing U+00B7 with U+002E. Apply the same transformation to predictions in a separately labeled sensitivity analysis. There is no implied zero before a leading point. A scan does not determine the original character encoding.

## Sampling and checks

| Series | Selected pages and numeric blocks | Candidate fields | Disputed | Other exclusions | Scored |
| --- | --- | ---: | ---: | ---: | ---: |
| Census | 2, 6, 10 · population, density, change and annual estimates | 252 | 12 | 13 | 227 |
| Observatories’ Year Book | 25, 37 · pressure extremes and hourly humidity | 420 | 2 | 3 | 415 |
| Quarterly Weather Report | 18, 19 · air temperature and vapour tension | 288 | 3 | 8 | 277 |
| IRS | 69, 75 · income brackets and tax amounts | 240 | 0 | 0 | 240 |
| USDA | 1 · fuel, biomass, oils, grease and futures | 117 | 0 | 0 | 117 |
| Journal of Open Source Software | 3, 4 from different papers · performance and timing | 126 | 0 | 0 | 126 |
| **Test** | **12 pages** | **1,443** | **17** | **24** | **1,402** |
| FBI NICS · development | 1 · 25 rows from Colorado through Nebraska, first five numeric columns | 125 | 0 | 0 | 125 |

The selection is purposive. Sources needed traceable reuse terms and legible, coherent blocks with enough cells for page-local comparisons. Sampling was done before running the benchmark recognizers. Typeset, low-contrast, old-style numeral, mixed-weight and dense tabular examples were deliberately included. The unit is a **field at a distinct position**. Repeated amounts and identical neighboring columns are genuine. This is a small, clustered sample with U.S. and British sources and Latin digits. It cannot estimate natural prevalence in a production archive. Results condition on supplied localization. A reader may see better accuracy on the screened scan subset than in the full blocks.

**Scans.** A first Codex GPT-6 reader transcribed visual rows with page context. Column boundaries and row centers were set from the printed grids. Local ink projections or contrast thresholds tightened the boxes. Nearby source material and alternative document representations were visible during sourcing. Arithmetic cross-checks served as prompts to inspect the pixels again. An OCR-only, re-typeset Census mirror was excluded. The retained Census pixels come directly from the single full-page image object in each PDF page.

A separate Codex GPT-6 reader transcribed shuffled, numbered crops with no access to the first readings, source labels or OCR predictions. The second pass used 14 sheets of high-contrast crops and six sheets from the faded report. The latter used a 1% contrast stretch at each tail for reading only. The distributed pixels retain the original grayscale contrast. The readers share a model family, so correlated mistakes remain possible. **These are two machine readings, with no independent human sign-off.**

Of 960 pairs, 943 agreed literally. All 17 disagreements were quarantined. Of the agreements, 24 were also withheld because the second reader requested visual review or identified a stray mark. In the TSV, `review` records a doubtful reading and `mark` a possible stray mark. Disagreement takes priority. Only the 919 unflagged agreements enter the test catalog. No prediction from an evaluated system resolved a dispute.

**Born-digital pages.** The publisher’s visible PDF text and coordinates supplied the reference independently of any OCR system. A visual check of the rasterized crops accompanied text extraction. The source audit re-extracts text at every retained box. The verification input is the PNG. Its filename, catalog, PDF, flags and neighboring reference strings must be withheld from a pixel-only method except for the interface explicitly defined by the experiment. Score all claims in the designated scope, including failed reads.

**Typeface provenance.** The selected PDF fields use embedded ArialMT in the development sample, Helvetica World on the IRS pages and Latin Modern Sans or New Computer Modern Sans in the journal. The USDA file requests TimesNewRomanPSMT without embedding it. The resulting raster depends on the PDF renderer’s font substitution. Font names in the manifest are source declarations. For comparison, [Arimo](https://github.com/google/fonts/blob/main/ofl/arimo/DESCRIPTION.en_us.html) and [Tinos](https://github.com/google/fonts/blob/main/ofl/tinos/DESCRIPTION.en_us.html) target the metrics of Arial and Times New Roman respectively. Similar metrics do not establish that the glyph shapes match.

**Dependence.** Treat each publication series as a cluster. The two journal articles remain in one cluster. The 1873 and 1922 weather reports are different series and print settings but share a subject and a modern scan repository. A conservative sensitivity analysis can merge those two clusters. Neither weather spread half should be treated as independent of the other. Use the actual weights and split when comparing runs.

## Reproduction

From this directory, run the offline audit with Python 3.10+ and Pillow.

```sh
python audit.py
```

It checks the two catalogs against the annotations and manifest, including split separation, box geometry, non-overlap, exclusions, image dimensions, file and pixel digests, and local contrast. To revisit the sources, use an isolated Python 3.12 environment and an empty reconstruction directory.

```sh
python -m pip install -r requirements-rebuild.txt
python audit.py --sources work/originals --fetch --rebuild work/replica
```

This optional command fetches about 13.5 MB of commit-pinned files from GitHub, verifies them, regenerates the grayscale PNGs and JSONL, and checks born-digital text at each field center. Omit `--fetch` to use an existing cache. The canonical images are the distributed PNGs. Renderer, font substitution or PNG encoder differences can prevent byte reproduction on another platform. The source audit fails explicitly on those differences. The original environment used CPython 3.12, PDFium 153.0.7999.0, Pillow 13.0.0, pypdfium2 5.13.0 and pdfplumber 0.11.9 on Apple silicon.

For a new independent reading, give the reader only the 20 generated PNG sheets. Keep the repository and all previous labels out of their session.

```sh
python review.py prepare work/sheets
python review.py compare work/answers
```

Each answer file should share the sheet’s stem, such as `q01.txt`, with 48 whitespace-separated entries in numerical order. Preserve raised dots, commas, leading zeros and low periods. Use `?` for illegible fields. Do not infer missing digits. The comparison lists differences against the scored scan fields and leaves the frozen release unchanged. Annotations for quarantined cells can be reviewed separately in the TSV.

## Selection boundaries and provenance

**Census.** The [Statistical Abstract of the United States 1940](https://www.census.gov/library/publications/1941/compendia/statab/62ed.html) was issued by the U.S. Bureau of the Census in 1941. Page 2 uses table 3, years 1800–1940, population, population per square mile and numerical increase. Page 6 uses table 8, the first 12 rows and the first nine displayed year columns. Page 10 uses table 13, New England through Pennsylvania, 1928–1936. The [archived ten-page extract](https://github.com/cmoscardi/stat-abstract-explore/tree/6db13067711de87c4f9dfe1579a41dda7107a440/stat_abstracts_explore_doctr) preserves the source scans.

**Observatory.** The U.K. Air Ministry, Meteorological Office, *The Observatories’ Year Book 1922*, M.O. 259, was published by His Majesty’s Stationery Office in 1925. See the [title page](https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input/1922/input_y1922-p000.png). The Aberdeen pressure block is table 15, days 1–15 and January–June maximum and minimum. Humidity is table 39, September 1–20, hours 1 through noon.

**Quarter.** *Quarterly Weather Report*, appendix III, Birr Castle, Parsonstown, observations by R. Copeland for the Earl of Rosse in 1873. The [appendix introduction](https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input/1873/1873-000.png) and [contemporary series record](https://www.nature.com/articles/012101a0) document the period. The scan shows January and March observations for days 2–19, five temperature and three vapour-tension columns. Each printed page is one half of the original spread. Both British series come from [Florian Cochard’s archived scans](https://github.com/floriancochard/extract-data-from-paper/tree/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input).

**IRS and USDA.** Pages 69 and 75 of the [2018 Form 1040 instructions](https://www.irs.gov/pub/irs-prior/i1040gi--2018.pdf) contribute the first 20 rows by six columns of the first band on each page. USDA Livestock, Poultry & Grain Market News, *National Weekly Ag Energy Round-Up*, February 24, 2017, comes from the [archived report](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/examples/pdfs/ag-energy-round-up-2017-02-24.pdf). Rows with two numeric range endpoints give separate fields. The six selected regions are in the manifest. The charts and other values remain context. These are historical documents.

**FBI.** The development record is the [archived November 2015 report](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/examples/pdfs/background-checks.pdf) from the [FBI NICS series](https://www.fbi.gov/file-repository/cjis/nics_firearms_checks_-_month_year_by_state_type-archive.pdf/view).

**Scientific tables.** Page 3 of Walker Arce and James Gehringer (2021), [Biosensor Framework](https://doi.org/10.21105/joss.03455), supplies the regression, multiclass and binary values, excluding numeric class labels. Page 4 of Hua Huang, Tianshi Xu, Yuanzhe Xi and Edmond Chow (2026), [HiGP](https://doi.org/10.21105/joss.08621), supplies sample counts, RMSE and durations in tables 1–2, plus core counts and durations in table 3. The three printed dashes in table 2 have no numeric entry. Speedup and efficiency with suffixes are outside this block.

## Reuse

- The two *Journal of Open Source Software* pages are copyright their respective authors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated on the first page of each original. The images are grayscale rasterizations with no changes to the article content. Bounding boxes and readings are separate annotations. Retain the credits, DOI links, license link and change notice when redistributing. No endorsement is implied.
- The federal tables are U.S. government works. The reuse basis for this material in the United States is [17 U.S.C. §105](https://www.govinfo.gov/content/pkg/USCODE-2024-title17/html/USCODE-2024-title17-chap1-sec105.htm). This does not grant rights in third-party trademarks.
- The historical British publications predate the applicable copyright terms. See the [U.K. National Archives’ published Crown copyright guidance](https://www.nationalarchives.gov.uk/information-management/re-using-public-sector-information/crown-copyright-faqs/) and [U.S. Copyright Office Circular 22](https://www.copyright.gov/circs/circ22.pdf). The scans are reproductions of the historical pages. Only grayscale conversion and the stated page split were used.
- The project license applies to the new tools and original contributions in this directory. Source rights and attribution requirements remain as described above.
