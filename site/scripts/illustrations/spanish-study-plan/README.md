# Spanish study plan illustrations

These bilingual diagrams and social cards accompany Section 1.4. Text is
outlined in the SVGs, so the browser needs no Chinese font to render them.

From `site/`, with `fonttools` and `brotli` installed, run:

```sh
python scripts/illustrations/spanish-study-plan/generate.py /path/to/fonts /path/to/temp-card-directory
node scripts/illustrations/spanish-study-plan/social-cards.mjs /path/to/temp-card-directory
```

Use the 500 and 700 weight Noto Sans SC Fontsource 5.3.1 files documented in
[`early-pottery/README.md`](../early-pottery/README.md). The Python script
checks for missing glyphs and verifies label widths. It writes the six figures
under `public/images/personal/spanish-study-plan/` and the two intermediate
social card SVGs to the temporary directory. Only the social card PNGs are
published.
