# Spanish alphabet illustrations

These bilingual diagrams and social cards accompany Section 2.1. Text is
outlined in the SVGs, so the browser needs no Chinese or phonetic font.

From `site/`, with `fonttools` and `brotli` installed, run:

```sh
python scripts/illustrations/spanish-alphabet/generate.py /path/to/fonts /path/to/temp-card-directory
node scripts/illustrations/spanish-alphabet/social-cards.mjs /path/to/temp-card-directory
```

Use the font files listed in [`spanish-regions/README.md`](../spanish-regions/README.md).
The Python script checks for missing glyphs, verifies label widths, and confirms
that all 27 letters appear once. It writes six figures under
`public/images/personal/spanish-alphabet/` and two intermediate social card SVGs
to the temporary directory. Only the social card PNGs are published.

The letters, recommended names, and regional names follow the summary of the
2010 *Ortografía de la lengua española* published by ASALE. The four groups are
the lesson's own memory aid.
