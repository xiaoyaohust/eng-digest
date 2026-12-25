# Millet origins illustrations

Five original figures in English and Simplified Chinese accompany
`millet-farming-in-the-yellow-river-basin.md`, the first section of Chapter 5
in the China history column. Text is outlined into paths so the figures render
the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The font folder is the one described in `../plant-processing/README.md`; the
drawing helpers come from `../early-pottery/generate.py`. The fonts are not
committed. Output goes to `site/public/images/personal/millet-origins/`.
The script stops if a label would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/millet-origins/social-cards.mjs`.

## What the figures show

- `map`: Natural Earth land outlines and rivers from
  `../pleistocene/geography.json`, a sketched course for the Wei River, and
  rounded site coordinates. Colour separates grains dated directly, sites dated
  by associated material, and sites whose date or status is disputed.
- `evidence`: definitions used in the essay, and what charred seeds, husk
  phytoliths, starch grains, and bone isotopes can and cannot show.
- `pathway`: the sequence argued in the essay, after Fuller 2007 and Zhuang and
  Fuller 2024. It is an inference and shows no particular site.
- `two-millets`: growing seasons from Yang and others 2018; rainfall and yields
  from He and others 2022. The band at the bottom is a smooth curve crossing at
  about 6,000 years ago. Only its direction and date rest on evidence.
- `scope`: the plan of Chapter 5 and the start of Chapter 6.
