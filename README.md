# SEM Nano-Analyzer

Interactive desktop tool for nanoparticle size analysis of SEM (Scanning Electron Microscopy) images. Tune the segmentation live with sliders, calibrate the scale by drawing a line over the micrograph's own scale bar, and export publication-ready histograms, overlay images and CSV data.

![SEM Nano-Analyzer main window](docs/calibration-after.png)

## Features

**Live, slider-driven segmentation** — every control re-runs the pipeline instantly, so you see the effect on the detection overlay in real time:

- **Contrast (CLAHE)** — adaptive histogram equalization that recovers particles hiding in shadowed regions.
- **B/W Balance (Threshold)** — sets the binarization point for exact particle/background separation.
- **Separation (watershed)** — splits touching or overlapping particles that would otherwise be detected as one blob, using a distance-transform-seeded watershed.
- **Wrap Strength** — controls how tightly the final contour hugs each particle (tight outline vs. a looser surrounding ring).
- **Min. Area** — filters out detections below a size floor, useful when particles range over e.g. 100-1000 nm and only part of that range should count.
- **Min. Circularity** — keeps only shapes close to a circle (4πA/P²), rejecting debris and merged clusters.

**Two measurement modes:**

- *Spherical / Circular* — reports the area-equivalent diameter.
- *Irregular / Agglomerated* — reports max/min Feret-style lengths from the minimum-area bounding rectangle.

**Interactive calibration** — click *Draw Calibration Line*, drag a line along the scale bar printed on the micrograph, type its real value (nm/µm/mm), and the pixel-to-unit conversion is set. The instrument info bar below the line is cropped automatically so it can't contaminate the analysis.

| 1. Before calibration (default scale) | 2. Drawing the line over the scale bar | 3. After: real units everywhere |
|---|---|---|
| ![Before calibration](docs/calibration-before.png) | ![Drawing the calibration line](docs/calibration-drawing.png) | ![After calibration](docs/calibration-after.png) |

The pixel length of the drawn line is filled in automatically (*Reference line length*); you only type what the scale bar says (e.g. *1 µm*), and every measurement, histogram and CSV column switches to real units instantly.

**Manual measurements** — drag a line across any feature to measure it directly; manual values are labeled on the image and included in the statistics. *Undo Last Line* removes the most recent one, *Clear All* wipes them.

**Statistics & export:**

- Histogram with automatic bin selection (Sturges, capped) and a Gaussian fit (μ, σ), plus a summary box (mean, std. dev., min/max, N).
- **Save CSV** — full per-particle table (diameter, short side, circularity, auto/manual), so you can build your own plots in any tool.
- **Save Image** — the color-mapped detection overlay.
- **Save Histogram** — just the distribution panel, at the configured DPI.
- **Figure Size panel** — set exact width/height (inches) and DPI to match the aspect-ratio requirements of your target journal or thesis template, and lock the canvas to those pixel dimensions.

## Usage

```
pip install -r requirements.txt
python sem_analyzer.py
```

Requires Python 3.9+.

Typical workflow: **Open Image** → adjust *Contrast* / *Threshold* until particles are cleanly selected → raise *Separation* if touching particles merge → set *Min. Area* / *Min. Circularity* to reject noise → **Draw Calibration Line** over the scale bar and enter its real length → export CSV / image / histogram.

## License

MIT
