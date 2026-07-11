# SEM Particle Size Analyzer

A desktop tool for automated nanoparticle size analysis of SEM (Scanning Electron Microscopy) images. Built for materials-science workflows where you need publication-ready size-distribution figures and statistics straight from raw micrographs.

![Size distribution histogram with Gaussian fit](docs/histogram.png)

## What it does

1. **Automatic scale-bar detection** — locates the instrument info bar at the bottom of the micrograph and measures the scale bar in pixels, so the nm/px calibration requires no manual clicking (you only type the scale-bar length, e.g. 200 nm).
2. **Particle detection** — a Hough circle transform tuned automatically from a distance-transform estimate of the typical particle radius, followed by filtering of overlapping detections.
3. **Statistics** — per-particle diameter list, binned size distribution, and a Gaussian fit (μ, σ) of the histogram.
4. **Publication-quality output** — single-column (~89 mm) figures at 600 dpi (PNG/PDF/TIFF) with journal-style tick/axis settings, plus a full Excel report (particle list, distribution table, summary statistics).

![Detection overlay](docs/detection.png)

## Usage

**GUI application:**

```
python sem_analiz_app.py
```

Select an image → enter the scale-bar length in nm → *Analyze*. Tabs show the histogram, a detection-overlay image for visual QA, and a text summary. *Save results* writes the figures and the Excel report.

**Command line / batch:**

```
python sem_boyut_analizi.py path/to/image.tif 200
```

**Headless self-test** (runs the full pipeline without opening a window):

```
python sem_analiz_app.py --selftest path/to/image.tif
```

## Installation

```
pip install -r requirements.txt
```

Requires Python 3.9+.

## Notes

- The UI language is Turkish (the tool was built for my own thesis lab work); the analysis engine (`sem_boyut_analizi.py`) is importable as a module and fully separable from the GUI.
- Detection is optimized for roughly spherical, well-separated nanoparticles on a darker substrate. Heavily agglomerated samples will need parameter tweaks.

## License

MIT
