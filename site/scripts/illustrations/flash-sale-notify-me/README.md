# Flash Sale Notify Me design figures

Six original diagrams in English and Simplified Chinese accompany
`src/content/system-design/flash-sale-notify-me.md` and its translation. Both
language versions are drawn from one layout in `generate.py`, so figure
numbering, structure, and placement stay identical across languages. The
generator reuses the measuring SVG toolkit in `../email-system/svgkit.py`.

Run from `site/`:

```sh
python3 scripts/illustrations/flash-sale-notify-me/generate.py
node scripts/illustrations/flash-sale-notify-me/render-social.mjs
```

SVGs go to `public/images/system-design/flash-sale-notify-me/<figure>-{en,zh}.svg`,
and the 1200x630 share cards go to `public/social/flash-sale-notify-me{,.zh-CN}.png`.
The generator requires Pillow and fails if any label would overflow its box.
Each SVG has its own light panel, so it stays readable under both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `architecture` | High-level architecture |
| 2 | `send-timeline` | Finishing before the sale opens |
| 3 | `subscribe-handshake` | Someone subscribes after the scan has started |
| 4 | `reliable-delivery` | Reliable delivery |
| 5 | `reschedule` | When a sale moves or is canceled |
| 6 | `restock-waves` | Restock alerts in waves |
