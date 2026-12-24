# Spanish regions illustrations

Three original figures in English and Simplified Chinese accompany
`where-spanish-is-spoken-and-regional-differences.md`, section 1.1 of
*Spanish from Zero to Advanced* in the Spanish Learning column. Text is
outlined into paths so the figures render the same without an installed CJK or
phonetic font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The drawing helpers are imported from `../early-pottery/generate.py`. The
folder must hold the 500 and 700 weight `.woff2` files of:

- `noto-sans-sc-chinese-simplified-*-normal` from Fontsource's Noto Sans SC
  5.3.1: https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
- `noto-sans-greek-*-normal` and `noto-sans-latin-ext-*-normal`, for phonetic
  symbols, from Fontsource's Noto Sans 5:
  https://cdn.jsdelivr.net/npm/@fontsource/noto-sans@5/files/

Both families use the SIL Open Font License 1.1 (see `../../fonts/OFL.txt`).
The fonts are not committed. Output goes to
`site/public/images/personal/spanish-regions/`. The script stops if a label
would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/spanish-regions/social-cards.mjs`.

## What the figures show

- `map`: outlines from Natural Earth 1:110m countries (public domain), reduced
  to `geography.json` by `geography.py`. Countries are colored by the variety
  most associated with them, which is a rough guide. The 21 countries and
  territories, the nine groups of varieties, and the United States figure
  follow the Instituto Cervantes report *El español: lengua para el mundo
  2026*. Pronunciation clues follow the Instituto Cervantes *Catálogo de voces
  hispánicas*, and forms of address follow the *Diccionario panhispánico de
  dudas* of the RAE and ASALE.
- `compare`: main tendencies in most of Spain, Mexico, and Buenos Aires.
- `strategy`: the study advice given in the lesson, with the book's own stages.
