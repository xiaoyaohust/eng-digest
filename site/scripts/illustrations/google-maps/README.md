# Google Maps system design figures

Six original diagrams in English and Simplified Chinese accompany
`src/content/system-design/google-maps.md` and its translation. Both languages
are drawn from one layout in `generate.mjs`, so structure and placement stay
identical.

Run from `site/`:

```sh
node scripts/illustrations/google-maps/generate.mjs
node scripts/illustrations/google-maps/render-social.mjs
```

SVGs go to `public/images/system-design/google-maps/<figure>-{en,zh}.svg`, and
the 1200x630 share cards go to `public/social/google-maps{,.zh-CN}.png`. The
generator needs Python with `fonttools` and `brotli` to embed a Noto Sans SC
subset in the Chinese files (set `PYTHON` to use a virtual environment). It fails
if a label would leave its box. Each SVG is 420 units wide so text stays readable
on phones, and it has its own dark panel, so it reads the same in both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `capacity` | Capacity at one billion daily users |
| 2 | `architecture` | Architecture and its three paths |
| 3 | `tiles` | P0.1 |
| 4 | `routing` | P0.2 |
| 5 | `traffic` | P0.3 |
| 6 | `navigation` | P1.1, P2.1, and P2.2 |
