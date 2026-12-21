# Postglacial environment illustrations

Five original figures in English and Simplified Chinese accompany
`environmental-change-after-the-last-glacial-maximum.md`, the first section of
Chapter 4 in the China history column. They are editorial SVG assets,
independent of JavaScript and the site build. Text is outlined into paths so
the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/postglacial-environment/`. The script stops if a
label would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/postglacial/social-cards.mjs`, which uses the
installed Playwright browser and the site's Noto Serif SC package.

## What the figures show

- `coastlines`: modern coasts drawn from rounded coordinates, and a schematic
  shoreline for a sea level about 120 metres lower that follows the outer
  shelf, joins Taiwan to the mainland, and keeps a narrow channel west of
  Kyushu. Former river courses are schematic. None of it is survey data.
- `climate-swings`: interval boundaries follow the Greenland event framework
  (Rasmussen and others 2014) and the Younger Dryas dates of Cheng and others
  (2020). The monsoon line only follows the shape of the Hulu and Dongge
  stalagmite records. The sea level line passes through rounded values
  consistent with Lambeck and others (2014) and the Meltwater Pulse 1A timing of
  Deschamps and others (2012). Neither line plots original data.
- `north-south`, `comparisons`, `causal-chain`: text diagrams summarising the
  essay. Their sources are cited in the essay itself.
