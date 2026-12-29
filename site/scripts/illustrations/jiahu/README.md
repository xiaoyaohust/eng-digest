# Jiahu illustrations

From `site/`, with Python fonttools and the site's npm and Chromium dependencies installed:

```sh
python scripts/illustrations/jiahu/generate.py
node scripts/illustrations/jiahu/social-cards.mjs
```

The five pairs of original SVG plates reuse the drawing helpers in `../mixed-subsistence/generate.py` and outline every label from the bundled Noto Sans SC. The map uses the repository's Natural Earth basemap, with the Huai, Sha, and Ying Rivers and the climate transition band added by hand as approximations. The village plans are schematic and do not reproduce excavation plans. The plant percentages are read from figure 2 of Zhao Zhijun's 2010 paper cited in the essay. Flute hole and note counts follow the 2004 tonal study. The carved signs are sketches of commonly listed forms and do not trace particular artifacts.

The 1200 × 630 social cards share one original vignette of a red crowned crane, a mended seven hole flute, and a tortoise shell with pebbles. Playwright checks the fit and the use of the local Noto Serif SC font before taking each screenshot.
