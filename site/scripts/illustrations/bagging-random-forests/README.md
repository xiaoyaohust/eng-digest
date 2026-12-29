# Bagging and random forest figures

Run from `site/` with Python, NumPy, and Matplotlib installed:

```sh
python scripts/illustrations/bagging-random-forests/generate.py
```

The script executes the Python block in
`src/content/ai/bagging-and-random-forests.md`, which takes about 20 seconds,
and draws the English and Chinese SVG figures and 1200 × 630 share cards. Text
is outlined with the bundled Noto Sans SC font, so no figure depends on the
reader's fonts. A missing glyph stops the run.

| Figure | Source stem | Content |
| --- | --- | --- |
| 1 | `variance-floor` | The variance formula for two correlations |
| 2 | `bagging-vs-forest` | Bootstrap samples and the features searched at each node |
| 3 | `measured-errors` | Test error, OOB error, and estimated correlation |
