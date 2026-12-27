# Primary-Replica KV Store figures

Two original figures and one share card, each in English and Simplified Chinese,
accompany `src/content/coding/primary-replica-kv-store.md` and its
translation in `src/content/translations/coding/primary-replica-kv-store.md`.
Both language versions come from one layout, so structure and placement match.

Run from `site/` with `fonttools` and `brotli` installed:

```sh
python scripts/illustrations/primary-replica-kv-store/generate.py <font folder>
node scripts/illustrations/primary-replica-kv-store/render-social.mjs
```

The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Text is outlined into paths, so the figures look
the same without an installed CJK font, and the script stops if a label would
overflow its box or the frame. Output goes to
`public/images/coding/primary-replica-kv-store/<figure>-{en,zh}.svg`.

`render-social.mjs` writes the 1200x630 share cards to
`public/social/primary-replica-kv-store{,.zh-CN}.png`. It uses system
fonts and fails if text overflows or a Chinese glyph is missing.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `replication-flow` | How one write moves through the system |
| 2 | `version-check` | Follow-up: keeping primary and replicas in sync |
