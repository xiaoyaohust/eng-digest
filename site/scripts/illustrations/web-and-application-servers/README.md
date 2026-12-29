# Web and application server figures

The four diagrams share a layout across English and Simplified Chinese.
The generator uses the Canvas and font checks from the
[Server-Sent Events figures](../server-sent-events/README.md). It draws labels
with Noto Sans SC glyph paths and stops if a glyph is missing or exceeds its box.

Install the site's npm dependencies and use the two Noto Sans SC font files and
Python dependencies listed in the linked README. Run from `site/`.

```sh
python scripts/illustrations/web-and-application-servers/generate.py /path/to/fonts
```

| Figure | SVG pair | Content |
| --- | --- | --- |
| 1 | `request-path-{en,zh}.svg` | Slow upload buffering and the static file path |
| 2 | `concurrency-{en,zh}.svg` | TCP acceptance and four ways to schedule waiting connections |
| 3 | `upstream-{en,zh}.svg` | Buffering, streaming, and stale connection reuse |
| 4 | `drain-{en,zh}.svg` | Process reload and Kubernetes termination |

The script saves SVGs in `public/images/field-notes/web-and-application-servers/`
and 1200 × 630 share cards in `public/social/`.
