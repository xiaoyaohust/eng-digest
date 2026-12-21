# Early pottery illustrations

Five original figures in English and Simplified Chinese accompany
`emergence-of-pottery-and-its-early-uses.md`, the second section of Chapter 4
in the China history column. They are editorial SVG assets, independent of
JavaScript and the site build. Text is outlined into paths so the figures
render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. The simplified Chinese subset lacks a few
characters (for example 羼, ℃ and ≤), so labels avoid them. Output goes to
`site/public/images/personal/early-pottery/`. The script stops if a label
would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/early-pottery/social-cards.mjs`, which uses the
installed Playwright browser and the site's Noto Serif SC package.

## What the figures show

- `sites`: Natural Earth land outlines and Yellow River and Yangtze lines,
  reused from `../pleistocene/geography.json`, with rounded site coordinates.
  The lower Amur line is schematic. Ages are rounded from the studies cited in
  the essay; Qingtang has no published pottery date yet and is shown in grey.
- `firing`: making and firing steps. The temperature scale marks the
  measurements on Zengpiyan, Donghulin, and Nanzhuangtou sherds summarised by
  Yu Yongbin (2024).
- `vessels`: schematic round based and flat based shapes, generalised from
  published reconstructions, not drawn from individual vessels.
- `paths`: rounded dates for pottery and farming in East Asia and Southwest
  Asia, as given in the essay.
- `consequences`: a text diagram of the causal chain argued in the essay.
