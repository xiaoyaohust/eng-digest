# Spanish vowel illustrations

Section 2.2 uses three original figures in English and Simplified Chinese. All
labels are outlined from the same fonts used for the
[Spanish regions figures](../spanish-regions/README.md), so Chinese and IPA do
not depend on fonts installed in the browser.

From `site/`, with `fonttools` and `brotli` installed, run:

```sh
python scripts/illustrations/spanish-vowels/generate.py /path/to/fonts /path/to/temp-cards
node scripts/illustrations/spanish-vowels/social-cards.mjs /path/to/temp-cards
```

The script checks for missing glyphs and checks the width of labels against
their layout. The figures and 1200 × 630 previews go to
`public/images/personal/spanish-vowels/`. The vowel positions are relative and
the glide curves are schematic. See the article for the teaching sources.
