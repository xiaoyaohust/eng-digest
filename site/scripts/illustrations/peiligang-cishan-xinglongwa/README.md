# Peiligang, Cishan, and Xinglongwa illustrations

From `site/`, with Python fonttools and the site's npm and Chromium dependencies installed:

```sh
python scripts/illustrations/peiligang-cishan-xinglongwa/generate.py
node scripts/illustrations/peiligang-cishan-xinglongwa/social-cards.mjs
```

The five pairs of original SVG plates reuse the drawing helpers in `../mixed-subsistence/generate.py` and outline every label from the bundled Noto Sans SC. The map uses the repository's Natural Earth basemap. Shaded areas are approximate, and the dashed line marks a possible direction of contact. The village plans are schematic and do not reproduce excavation plans. The objects are drawn from published descriptions and do not trace particular artifacts. Starch percentages come from the study of eight Peiligang slabs cited in the essay.

The 1200 × 630 social cards share one original vignette of a footed grinding slab, a vessel on three supports, and a jade slit ring. Playwright checks the fit and the use of the local Noto Serif SC font before taking each screenshot.
