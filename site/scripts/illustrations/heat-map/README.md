# Heat Map system design figures

Six original diagrams in English and Simplified Chinese accompany
`src/content/system-design/heat-map.md` and its translation. Both languages are
drawn from one layout in `generate.mjs`, so structure and placement stay identical.

Run from `site/`:

```sh
python scripts/illustrations/heat-map/geometry.py        # only if the H3 outlines change
node scripts/illustrations/heat-map/generate.mjs
node scripts/illustrations/heat-map/render-social.mjs
```

SVGs go to `public/images/system-design/heat-map/<figure>-{en,zh}.svg`, and the
1200x630 share cards go to `public/social/heat-map{,.zh-CN}.png`. The generator
needs Python with `fonttools` and `brotli` to embed a Noto Sans SC subset in the
Chinese files (set `PYTHON` to use a virtual environment). It fails if a label
leaves its box or overlaps another label. Each SVG is 420 units wide so text stays
readable on phones, and it has its own dark panel, so it reads the same in both
site themes.

`geometry.json` holds real H3 outlines from the `h3` Python package: the 544 r9
cells whose centers lie in tile 12/656/1583, and one r7 cell with its 49 r9
descendants.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `architecture` | Architecture: a write path and a read path |
| 2 | `spatial-rollup` | The spatial model |
| 3 | `hot-cell` | P0.1 |
| 4 | `query-planner` | P0.2 |
| 5 | `rendering` | P1.4 |
| 6 | `correction-sharding` | P2.1, P2.2, and sharding |
