# Flash Sale System design figures

Five original diagrams in English and Simplified Chinese accompany
`src/content/system-design/flash-sale-system.md` and its translation. Both
language versions are drawn from one layout in `generate.py`, so figure
numbering, structure, and placement stay identical across languages. The
generator reuses the measuring SVG toolkit in `../email-system/svgkit.py`.

Run from `site/`:

```sh
python3 scripts/illustrations/flash-sale-system/generate.py
node scripts/illustrations/flash-sale-system/render-social.mjs
```

SVGs go to `public/images/system-design/flash-sale-system/<figure>-{en,zh}.svg`,
and the 1200x630 share cards go to `public/social/flash-sale-system{,.zh-CN}.png`.
The generator requires Pillow and fails if any label would overflow its box.
Each SVG has its own light panel, so it stays readable under both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `traffic-funnel` | 2. Capacity: a funnel and a hot row |
| 2 | `architecture` | 3. High-level architecture |
| 3 | `redis-gate` | 7. P0.1 Purchase without overselling |
| 4 | `payment-race` | 9. P0.3 Timed payment and stock release |
| 5 | `waiting-room` | 10. P1.1 A fair waiting room |
