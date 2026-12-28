# Farming, population, and settlement illustrations

From `site/`, with Python fonttools and the site's npm and Chromium dependencies installed:

```sh
python scripts/illustrations/farming-population/generate.py
node scripts/illustrations/farming-population/social-cards.mjs
```

The five pairs of original SVG plates reuse the drawing helpers in `../mixed-subsistence/generate.py` and outline every label from the bundled Noto Sans SC. The map uses the repository's Natural Earth basemap. Its arrows show general directions and rounded dates from the sources cited in the essay. The large village plan is a schematic based on the published layout of Jiangzhai phase I, and the curves in the ledger plate are conceptual, with no measured values.

The 1200 × 630 social cards share one original vignette of a ditched village. Playwright checks the fit and the use of the local Noto Serif SC font before taking each screenshot.
