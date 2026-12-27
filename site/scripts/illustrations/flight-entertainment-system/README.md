# Flight Entertainment System design figures

Six original diagrams in English and Simplified Chinese accompany
`src/content/system-design/flight-entertainment-system.md` and its translation.
Both languages are drawn from one layout in `generate.mjs`, so structure and
placement stay identical.

Run from `site/`:

```sh
node scripts/illustrations/flight-entertainment-system/generate.mjs
node scripts/illustrations/flight-entertainment-system/render-social.mjs
```

SVGs go to `public/images/system-design/flight-entertainment-system/<figure>-{en,zh}.svg`,
and the 1200x630 share cards go to `public/social/flight-entertainment-system{,.zh-CN}.png`.
The generator needs Python with `fonttools` and `brotli` to embed a Noto Sans SC
subset in the Chinese files (set `PYTHON` to use a virtual environment). It fails
if a label would leave its box. Each SVG is 420 units wide so text stays readable
on phones, and it has its own dark panel, so it reads the same in both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `capacity` | Fleet distribution |
| 2 | `architecture` | Ground to aircraft architecture |
| 3 | `installation` | P0.2 |
| 4 | `failover` | P0.3 |
| 5 | `security` | P0.4 |
| 6 | `state-flows` | P1.1 |
