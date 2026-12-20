# Packaged demonstration materials

The relay example is an original synthetic illustration. Its readings come from two local OCR runs and a later Apple Vision run on a hosted Mac.

The Aberdeen sheet reproduces page 25 of *The Observatories’ Year Book, 1922*, M.O. 259. U.K. Air Ministry, Meteorological Office, His Majesty’s Stationery Office, 1925. Public-domain historical scan, separated from the original spread and converted to grayscale. [Source spread](https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input/1922/input_y1922-p028.png) · [Provenance, labels and reuse](https://github.com/nazeeh111/inkproof/tree/main/benchmarks/corpus)

The accompanying JSON contains measured word rectangles, display names and three OCR captures. The digit strings are predictions. This package includes no OCR weights.

The well example reproduces pages 120 and 144 of *Water-Supply Paper 887*
(1942). Credit the U.S. Geological Survey, Leland K. Wenzel and Vinton C.
Fishel. The page images were extracted, converted to grayscale at native
resolution and stored as a two-page TIFF. No endorsement is implied.
[Publication record](https://pubs.usgs.gov/publication/wsp887) ·
[Coordinates, credits and provenance](https://github.com/nazeeh111/inkproof/tree/main/benchmarks/engineering)

The original image pixels are unchanged in the TIFF. The contrast controls
in the example are separate interventions on one mark. Page 120 uses
PP-OCRv6 text. Page 144 uses the controlled test claims, which contain
deliberate errors. The shape evidence is a later diagnostic.

The Birr Castle weather table is page 18 of the Quarterly Weather Report,
appendix III, observations by R. Copeland for the Earl of Rosse, January
1873, Parsonstown. The page is one half of a public-domain historical
[spread](https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input/1873/1873-001.png)
from Florian Cochard’s archived scans, converted to grayscale. Its exact
two-by-two repetition is retained. Both historical examples score only
the recorded PP-OCRv6 submission. Tesseract and Apple Vision readings
are for comparison. [Reader settings and results](https://github.com/nazeeh111/inkproof/tree/main/benchmarks/results/vision)

The point-placement tool includes two small, unmodified grayscale windows.
One comes from page 82 of *U.S. Standard Atmosphere, 1976* by NOAA, NASA
and the U.S. Air Force. [Original source and orientation](https://github.com/nazeeh111/inkproof/tree/main/benchmarks/atmosphere)
The second comes from page 18 of the 1873 Birr Castle table credited above.
Coordinates, grayscale bytes and source hashes travel with each window.

Supplemental consistency scores in judge.json were measured after the
original evaluation. They use OpenBMB MiniCPM-OCR Jev, F16 GGUF, with
Tinos 48 and the original cropped scans. InkProof does not load model
weights. [Scores, controls and runtime](https://github.com/nazeeh111/inkproof/tree/main/benchmarks/results/jev)
