# Browser and mobile app field note graphics

Run from `site/` with the two Noto Sans SC WOFF2 faces and the Python packages
described in [the Server Sent Events figure instructions](../server-sent-events/README.md).

```sh
python scripts/illustrations/browsers-and-mobile-apps/generate.py <font folder>
node scripts/illustrations/browsers-and-mobile-apps/render-social.mjs <font folder>
```

Both languages share one layout. Glyphs are outlined, and the script stops on a
missing glyph or an overflowing label. The share card script stops if Chromium
falls back from the supplied Chinese font.

| Figure | Source stem | Mechanism |
| --- | --- | --- |
| 1 | `request-to-render` | Browser processes, network setup, and render blocking |
| 2 | `cache-and-outbox` | Read caches and the durable write path |
| 3 | `radio-and-lifecycle` | Radio tail, network change, and app suspension |
| 4 | `client-boundary` | Direct calls, backends for frontends, and version differences |
