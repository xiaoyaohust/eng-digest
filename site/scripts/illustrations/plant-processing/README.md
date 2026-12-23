# Plant processing illustrations

Five original figures in English and Simplified Chinese accompany
`plant-resources-and-grain-processing.md`, the third section of Chapter 4 in
the China history column. Text is outlined into paths so the figures render
the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The drawing helpers are imported from `../early-pottery/generate.py`. The
folder must hold the 500 and 700 weight `.woff2` files of three subsets from
Fontsource's Noto Sans SC 5.3.1 (SIL Open Font License 1.1, see
`../../fonts/OFL.txt`): `noto-sans-sc-chinese-simplified-*-normal`, plus
`noto-sans-sc-33-*-normal` and `noto-sans-sc-64-*-normal` for two characters
the main subset lacks (辿 and 栝):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/plant-processing/`. The script stops if a label
would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/plant-processing/social-cards.mjs`.

## What the figures show

- `evidence`: a schematic slab and roller, a magnified surface, and what each
  kind of evidence can and cannot show.
- `sites`: Natural Earth land outlines and rivers from
  `../pleistocene/geography.json`, with rounded site coordinates. The Qinling
  and Huai line is schematic. Ages are rounded from the studies in the essay.
- `processing`: generalised steps from archaeology, an ethnographic study of
  acorn processing in South Korea, and the *Jiuhuang bencao* of 1406.
- `pathways`: north China, south China, and the Levant compared.
- `feedback`: the causal loop argued in the essay. Dashed lines mark
  inferences that the finds cannot yet test.
