# Adrift in space illustrations

Three original figures in English and Simplified Chinese accompany
`adrift-in-space.md` in History Talks. They are editorial SVG assets,
independent of JavaScript and the site build. Text is outlined into paths so
the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/adrift-in-space/`.

The 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/adrift-in-space/social-cards.mjs`. They crop the
top of the `two-paths` figure.

## Sources

The article's reference list covers every date and figure.

- `boundary`: accounts of the altitude at which Soyuz 11 lost pressure differ.
  NASA gives about 80 miles (129 km), RussianSpaceWeb 150 km, Spacefacts 168 km.
  The count of spacewalkers adds the national totals as of September 2025.
- `two-paths`: solid boxes rest on observation, tests, or hardware manuals.
  Dashed boxes are inferences. The suit operates at 4.3 psid and its relief
  valve cracks at 4.7 psid or more (EMU hardware data book, items 113 and 146).
- `spectrum`: orbital lifetimes follow the NASA Orbital Debris Program Office.
  The bar ends for the first two bands are approximate, on a log scale.
