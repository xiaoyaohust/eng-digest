# Connection pools field note figures

Five original figures in English and Simplified Chinese accompany
`src/content/field-notes/connection-pools.md` and its translation in
`src/content/translations/field-notes/connection-pools.md`. Both language versions
come from one layout in `generate.py`, which reuses the canvas, outlined text,
and overflow checks of `../server-sent-events/generate.py`.

Run from `site/`:

```sh
python scripts/illustrations/connection-pools/generate.py <font folder>
node scripts/illustrations/connection-pools/render-social.mjs
```

The font folder and Python packages are described in
`../server-sent-events/README.md`. The first command writes
`public/images/field-notes/connection-pools/<figure>-{en,zh}.svg`. The second uses
the installed Playwright Chromium and writes the 1200x630 share cards
`public/social/connection-pools.png` and `public/social/connection-pools.zh-CN.png`.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `lifecycle` | What a pool keeps track of |
| 2 | `sizing` | How large the pool should be |
| 3 | `protocols` | Pools for HTTP |
| 4 | `proxy` | A pool outside the application |
| 5 | `failures` | Failures that start in the pool |
