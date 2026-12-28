# Mixed subsistence illustrations

From `site/`, with Python fonttools and the site's npm and Chromium dependencies installed:

```sh
python scripts/illustrations/mixed-subsistence/generate.py
node scripts/illustrations/mixed-subsistence/social-cards.mjs
```

The five pairs of original SVG plates use outlined glyphs from the bundled Noto Sans SC. The map uses the repository's Natural Earth basemap for orientation and rounded site coordinates. The other plates are qualitative schematics informed by the sources cited alongside them in the essay.

The 1200 × 630 social cards use the same original rice, fish, and acorn vignette in each language. Playwright checks the fit and the use of the local Noto Serif SC font before taking each screenshot.
