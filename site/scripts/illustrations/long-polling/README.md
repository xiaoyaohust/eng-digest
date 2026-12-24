# Long Polling field note figures

Five original figures in English and Simplified Chinese accompany
`src/content/field-notes/long-polling.md` and its translation in
`src/content/translations/field-notes/long-polling.md`. Both language versions
come from one layout in `generate.py`, which reuses the canvas, outlined text,
and overflow checks of `../server-sent-events/generate.py`.

Run from `site/`:

```sh
python scripts/illustrations/long-polling/generate.py <font folder>
node scripts/illustrations/long-polling/render-social.mjs
```

The font folder and Python packages are described in
`../server-sent-events/README.md`. The first command writes
`public/images/field-notes/long-polling/<figure>-{en,zh}.svg`. The second uses
the installed Playwright Chromium and writes the 1200x630 share cards
`public/social/long-polling.png` and `public/social/long-polling.zh-CN.png`.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `poll-timelines` | Let the request wait |
| 2 | `server-waiters` | What the server holds while it waits |
| 3 | `timeout-chain` | The timeout chain |
| 4 | `scale-out` | From one process to a global service |
| 5 | `transport-choice` | Comparing the alternatives |
