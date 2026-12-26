# Rice origins illustrations

Five original figures in English and Simplified Chinese accompany
`rice-farming-in-the-yangtze-river-basin.md`, the second section of Chapter 5
in the China history column. Text is outlined into paths so the figures render
the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The drawing helpers come from `../early-pottery/generate.py`. The folder must
hold the 500 and 700 weight `.woff2` files of two subsets from Fontsource's
Noto Sans SC 5.3.1 (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
`noto-sans-sc-chinese-simplified-*-normal`, plus `noto-sans-sc-77-*-normal`
for one character the main subset lacks (垱):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/rice-origins/`. The script stops if a label would
overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/rice-origins/social-cards.mjs`.

## What the figures show

- `evidence`: schematic scars after Zheng and others 2007 and Fuller and others
  2009; the two bars are the modern soil averages in Huan and others 2015.
- `map`: Natural Earth land outlines and rivers from
  `../pleistocene/geography.json`, sketched courses for the Huai, Han, and
  Qiantang rivers, the Yangtze estuary, and the lakes, and rounded site
  coordinates. The modern coastline is used, not that of the Neolithic.
- `curve`: Lower Yangtze percentages from Ma and others 2018; Jiahu and
  Baligang from the table in Pan 2023. Points sit at the middle of each period.
  Dates for the later Liangzhu points are approximate.
- `water`: generalised drawings after Zheng and others 2009, Fuller and Qin
  2009, and reports on Shi'ao and Maoshan. No panel copies a site plan.
- `scope`: Sections 1 and 2 compared, and the plan of the rest of Chapter 5.
