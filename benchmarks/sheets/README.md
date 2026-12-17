# Generated numeric blocks

These rasterized sheets are reproducible inputs, with the exact image bytes used for the study. Each font supplies three sheets with 90 localized fields each. The printed labels were sampled before rendering. The engine receives only the box and a candidate reading. The [generator](../synthetic.py) uses fixed seeds, 4× oversampling, attenuation, varying scan phase and contrast, a Gaussian point-spread approximation and small baseline drift. The **print**, **fax** and **micro** labels refer to simulated conditions with nominal 26, 16 and 11 pixel zero heights, not physical devices.

- Development includes Barlow Medium, Lato, Lora, Crimson Text and Inconsolata.
- Testing includes Bitter, Oswald, Work Sans, Libre Baskerville, Source Code Pro, Noto Sans, Vollkorn and EB Garamond.
- Neither split supplies typefaces to the engine. See [font files and licenses](../../docs/fonts.md).

Regenerate in a separate directory with `python -m benchmarks.synthetic --split test --out runs/sheets`. Compare the raster hashes before reusing captured model reads. If library versions change a raster, use the checked-in PNGs for exact replay or rerun every competing system on the new bytes.
