# Load balancer field note graphics

Run from `site/` with the two Noto Sans SC WOFF2 faces and the Python packages
described in [the Server Sent Events figure instructions](../server-sent-events/README.md).

```sh
python scripts/illustrations/load-balancers/generate.py <font folder>
node scripts/illustrations/load-balancers/render-social.mjs <font folder>
```

Both languages share one layout. Glyphs are outlined, and the script stops on a
missing glyph or an overflowing label. The share card script stops if Chromium
falls back from the supplied Chinese font.

| Figure | Source stem | Mechanism |
| --- | --- | --- |
| 1 | `data-paths` | Where connections end, who carries responses, and choices per connection or request |
| 2 | `two-tiers` | ECMP, identical L4 tables, L7 proxies, and the loss of each kind of machine |
| 3 | `algorithms` | Herds on old load reports, tail latency, and keys moved by three hash methods |
| 4 | `backend-lifecycle` | Warm up, ejection, draining, and the panic threshold |

`simulate.py` needs only the Python standard library. It reproduces the queueing
and hashing numbers quoted in the article and drawn in Figures 1 to 3.
