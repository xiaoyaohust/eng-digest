# Early settlements illustrations

Five original figures in English and Simplified Chinese accompany
`early-holocene-settlements-and-mobility.md`, the fourth section of Chapter 4
in the China history column. Text is outlined into paths so the figures render
the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The font folder is the one described in `../plant-processing/README.md`; the
drawing helpers come from `../early-pottery/generate.py`. The fonts are not
committed. Output goes to `site/public/images/personal/early-settlements/`.
The script stops if a label would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/early-settlements/social-cards.mjs`.

## What the figures show

- `map`: Natural Earth land outlines and rivers from
  `../pleistocene/geography.json`, rounded site coordinates, and the schematic
  glacial shoreline used in `../postglacial/generate.py`. Present day land is
  drawn over the exposed shelf.
- `mobility`: the residential and logistical mobility described by Binford in
  1980, drawn as a schematic.
- `traces`: an imaginary section, not a particular site.
- `paths`: features reported for the sites named in the essay. The dashed row
  marks what the reports leave open.
- `chain`: the causal sequence argued in the essay. Dashed lines point to
  developments that belong to later chapters.
