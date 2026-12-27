# Animal domestication illustrations

Five original diagrams accompany Volume I, Chapter 5, Section 3 of the China history column. Both language versions use outlined glyphs and share the same dimensions.

From `site/`, run:

```sh
python scripts/illustrations/animal-domestication/generate.py /path/to/fonts
node scripts/illustrations/animal-domestication/social-cards.mjs
```

The generator uses the same Fontsource Noto Sans SC 5.3.1 subsets and Python dependencies documented in [early-pottery](../early-pottery/README.md). The card renderer uses the site's installed Noto Serif SC and Playwright Chromium. Both write to `site/public/images/personal/animal-domestication/`.

- Evidence draws on Hongo et al. (2021) for molars, You et al. (2024) for ages and Zhang et al. (2021) for isotopes. The bar groups represent separate datasets.
- The map uses the repository's Natural Earth geographic data and rounded site locations. The paired sites at Yuyao share a point at this scale.
- The pig management diagrams are original schematics informed by Wang et al. (2025), You et al. (2024) and Zhang et al. (2021), with no reconstructed site plans.
- The timeline marks reported finds and their date ranges, and the final figure compares the early animal combinations discussed in the essay.
