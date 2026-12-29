# Rate limiter figures

Two original figures and one share card, each in English and Simplified Chinese,
accompany `src/content/coding/rate-limiter-algorithms.md` and its
translation in `src/content/translations/coding/rate-limiter-algorithms.md`.
Both language versions come from one layout, so structure and placement match.
Every value in the first figure is computed by running the four algorithms.

Run from `site/` with `fonttools` and `brotli` installed:

```sh
python scripts/illustrations/rate-limiter-algorithms/generate.py <font folder>
node scripts/illustrations/rate-limiter-algorithms/render-social.mjs
```

The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Text is outlined into paths, so the figures look
the same without an installed CJK font, and the script stops if a label would
overflow its box or the frame. Output goes to
`public/images/coding/rate-limiter-algorithms/<figure>-{en,zh}.svg`.

`render-social.mjs` writes the 1200x630 share cards to
`public/social/rate-limiter-algorithms{,.zh-CN}.png`. It uses system
fonts and fails if text overflows or a Chinese glyph is missing.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `four-algorithms` | The same traffic through all four |
| 2 | `scaling-out` | Follow-up: many servers |
