# Employee Address History design figures

Five original diagrams in English and Simplified Chinese accompany
`src/content/system-design/employee-address-history.md` and its translation.
Both language versions are drawn from one layout in `generate.py`, so figure
numbering, structure, and placement stay identical across languages. The
generator reuses the measuring SVG toolkit in `../email-system/svgkit.py`.

Run from `site/`:

```sh
python3 scripts/illustrations/employee-address-history/generate.py
node scripts/illustrations/employee-address-history/render-social.mjs
```

SVGs go to `public/images/system-design/employee-address-history/<figure>-{en,zh}.svg`,
and the 1200x630 share cards go to `public/social/employee-address-history{,.zh-CN}.png`.
The generator requires Pillow and fails if any label would overflow its box.
Each SVG has its own light panel, so it stays readable under both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `architecture` | 3. High-level architecture |
| 2 | `valid-time-lookup` | 6. P0.1 Point-in-time lookup |
| 3 | `correction-split` | 8. P0.3 Historical correction |
| 4 | `cache-and-outbox` | 11. P1.2 Audit and change notification |
| 5 | `bitemporal` | 12. P2.1 Bitemporal extension |
