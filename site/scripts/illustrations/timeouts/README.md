# Timeouts field note figures

Five original figures in English and Simplified Chinese accompany
`src/content/field-notes/timeouts.md` and its translation in
`src/content/translations/field-notes/timeouts.md`. Both language versions come
from one layout in `generate.py`, which reuses the canvas, outlined text, and
overflow checks of `../server-sent-events/generate.py`.

Run from `site/`:

```sh
python scripts/illustrations/timeouts/generate.py <font folder>
node scripts/illustrations/timeouts/render-social.mjs
```

The font folder and Python packages are described in
`../server-sent-events/README.md`. The first command writes
`public/images/field-notes/timeouts/<figure>-{en,zh}.svg`. The second uses the
installed Playwright Chromium and writes the 1200x630 share cards
`public/social/timeouts.png` and `public/social/timeouts.zh-CN.png`.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `budget` | Every phase has its own timer |
| 2 | `timers` | Inside a timer |
| 3 | `propagation` | A deadline that travels |
| 4 | `outcomes` | A timeout does not say what happened |
| 5 | `two-sided` | Too short and too long |
