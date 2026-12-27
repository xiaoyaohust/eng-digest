# Retries field note graphics

Run from `site/` with the two Noto Sans SC WOFF2 faces and the Python packages
described in [the Server Sent Events figure instructions](../server-sent-events/README.md).
Use the same font directory for the PNGs and the SVGs.

```sh
python scripts/illustrations/retries/generate.py <font folder>
node scripts/illustrations/retries/render-social.mjs <font folder>
```

The SVG renderer uses one layout for both languages and outlines all glyphs.
It stops on missing glyphs or overflowing labels. The PNG renderer loads the
same fonts directly for Chinese and checks Chromium's actual font usage before
taking the 1200 × 630 screenshot.

| Figure | Source stem | Mechanism |
| --- | --- | --- |
| 1 | `amplification` | Nested attempts, ownership, and shared admission |
| 2 | `idempotency` | Request identity, commit, and result replay |
| 3 | `jitter` | Arrival histograms from a fixed seed with identical scales |
| 4 | `recovery` | Offered load and restored capacity after a transient trigger |
