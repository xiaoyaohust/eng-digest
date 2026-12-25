# Technology and political order illustrations

Three original figures in English and Simplified Chinese accompany
`technology-and-political-order.md` in History Talks. They are editorial SVG
assets, independent of JavaScript and the site build. Text is outlined into
paths so the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`).
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/technology-and-order/`.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/technology-and-order/social-cards.mjs`, which uses
the site's Playwright Chromium and Noto Serif SC. They crop the three timelines
of the `legitimacy` figure, which sit at the same position in both languages.

## Sources

The article's reference list covers every date and number in the figures.

- `uses` is the author's summary. The right column states what each row does
  not prove. Population figures for 1800 and 1860 follow OpenStax.
- `atlantic` is a schematic and not a map to scale. The Mars column is
  conjecture, apart from the signal delay (NASA) and the 1967 treaty.
- `legitimacy` uses points chosen by the author, evenly spaced. The note on the
  four steps to a federation marks them as conjecture.
