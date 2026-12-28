# Decision tree partition figures

Run from `site/` with Python, NumPy, and Matplotlib installed:

```sh
python scripts/illustrations/decision-tree-partitions/generate.py
```

The script executes the Python block in
`src/content/ai/how-decision-trees-partition-data.md` and draws the English and
Chinese SVG figures and 1200 × 630 share cards from its results. Text is
outlined with the bundled Noto Sans SC font, so no figure depends on the
reader's fonts. A missing glyph stops the run.

| Figure | Source stem | Content |
| --- | --- | --- |
| 1 | `partition-tree` | Battery feature space beside its decision tree |
| 2 | `impurity-curves` | Impurity functions and the zero-gain split |
| 3 | `measured-partitions` | Fitted regions on the disk and diagonal problems |
