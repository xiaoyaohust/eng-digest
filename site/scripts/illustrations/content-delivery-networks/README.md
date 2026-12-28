# Content delivery network field note graphics

Run from `site/` with the two Noto Sans SC WOFF2 faces and the Python packages
described in [the Server Sent Events figure instructions](../server-sent-events/README.md).

```sh
python scripts/illustrations/content-delivery-networks/generate.py <font folder>
node scripts/illustrations/content-delivery-networks/render-social.mjs <font folder>
```

Both languages share one layout. Glyphs are outlined, and the script stops on a
missing glyph or an overflowing label. The share card script stops if Chromium
falls back from the supplied Chinese font.

| Figure | Source stem | Mechanism |
| --- | --- | --- |
| 1 | `request-path` | Anycast and DNS steering, connection termination, and load time |
| 2 | `cache-tiers` | Hash ring inside a site and tiers between sites |
| 3 | `stampede-and-load` | Origin load by hit ratio, request collapsing, and four controls |
| 4 | `edge-and-data` | Edge code against the location of the data |
