# Pruning, complexity, and overfitting figures

Run from `site/` with Python, NumPy, and Matplotlib installed:

```sh
python scripts/illustrations/pruning-complexity-overfitting/generate.py
```

The script executes the Python block in
`src/content/ai/pruning-complexity-and-overfitting.md` up to the 20 repeated
runs, which no figure uses, and draws the English and Chinese SVG figures and
1200 × 630 share cards from its results. Text is outlined with the bundled Noto
Sans SC font, so no figure depends on the reader's fonts. A missing glyph stops
the run.

| Figure | Source stem | Content |
| --- | --- | --- |
| 1 | `complexity-curve` | Training and test error against leaf count |
| 2 | `weakest-link` | The first two collapses of the ten-pack tree |
| 3 | `cv-one-se` | Cross-validation scores and the 1-SE choice |
