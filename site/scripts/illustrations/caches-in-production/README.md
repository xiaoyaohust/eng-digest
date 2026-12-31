# Cache field note artwork

From `site/`, run the following with the Noto Sans SC 5.3.1 font directory,
`fonttools`, and `brotli` described in the [shared canvas instructions](../server-sent-events/README.md).

```sh
python scripts/illustrations/caches-in-production/generate.py <font-folder>
node scripts/illustrations/caches-in-production/render-social.mjs
```

Both editions share one layout. Visible labels use glyph outlines, and generation
stops if the font lacks a glyph or a label exceeds its bounds. The share cards
use the site's 1200 × 627 canvas. Intermediate social SVGs are written to
`.cache/caches-in-production/`.
