# Sources and reuse

This sample adapts table annotations by Thomas Schmidt, Jan Kamlah, Stefan Weil and Renat Shigapov, [UB-Mannheim/reichsanzeiger-gt 1.0.0](https://doi.org/10.5281/zenodo.10144428), Zenodo, 15 November 2023. The [release metadata](https://github.com/UB-Mannheim/reichsanzeiger-gt/blob/a5498863e83e9e020e61d347b45207e0a9bfe62a/METADATA.yml) credits transcribers Franziska Bartz, André Costa de Sousa, Sergej Ochkovskij and Dilara Öztürk. The University of Mannheim's OCR-D project collected and corrected the transcriptions.

The archived repository includes a [CC0 1.0 Universal dedication](https://github.com/UB-Mannheim/reichsanzeiger-gt/blob/a5498863e83e9e020e61d347b45207e0a9bfe62a/LICENSE). The [Zenodo record metadata](https://zenodo.org/api/records/10144428) specifies [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). Both permit redistribution and adaptation. This sample includes credit, links and an account of changes to satisfy the attribution terms. Retain this notice with copies of the sample. No endorsement is implied.

The images reproduce historical pages of *Deutscher Reichsanzeiger und Preußischer Staatsanzeiger* and earlier titles, held in the [Mannheim University Library digital edition](https://doi.org/10.7801/REICHSANZEIGER). The [data paper](https://www.sciencedirect.com/science/article/pii/S2352340924002439) identifies the original scans as carrying the [Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/). The mark describes public-domain status. The selected issues predate 1926. The [versioned image listing](https://github.com/UB-Mannheim/reichsanzeiger-gt/blob/a5498863e83e9e020e61d347b45207e0a9bfe62a/data/imageurls.list) and [download instructions](https://github.com/UB-Mannheim/reichsanzeiger-gt/blob/a5498863e83e9e020e61d347b45207e0a9bfe62a/data/download_images.sh) identify the scan service.

## Changes

The preparation selects a subset of numerical table cells and maps their line coordinates to native grayscale rectangular crops. It writes these as lossless PNGs. It derives the number of ASCII digits and an internal mark location from the deposited text. Exact strings stay in a separate audit catalog. Additional visual readings screen the crops for disagreement, illegibility, clipping and foreign ink. The review sheets have enlarged and rearranged the crops for inspection only. No part of the original newspaper or upstream reference is rewritten to settle a disagreement.

## Supplementary sample

This follow-up draws individual positions from the earlier eligible frame. It logs every intersection with a previous crop and preserves all new draws for analysis. Raw source scans and the original ZIP are omitted from the compact package. Source links, archive names, checksums and dimensions are in [the source manifest](sealed/originals.json).
