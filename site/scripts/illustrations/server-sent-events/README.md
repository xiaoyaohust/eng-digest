# Server-Sent Events field note figures

Five original figures in English and Simplified Chinese accompany
`src/content/field-notes/server-sent-events.md` and its translation in
`src/content/translations/field-notes/server-sent-events.md`. Both language
versions come from one layout in `generate.py`, so numbering, structure, and
placement match across languages.

Run from `site/` with `fonttools` and `brotli` installed:

```sh
python scripts/illustrations/server-sent-events/generate.py <font folder>
```

The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Text is outlined into paths, so the figures look
the same without an installed CJK font, and the script stops if a label would
overflow its box or the frame. Output goes to
`public/images/field-notes/server-sent-events/<figure>-{en,zh}.svg`.

The two 1200x630 share cards are rendered afterwards with
`node scripts/illustrations/server-sent-events/render-social.mjs`, which uses
the installed Playwright Chromium and writes `public/social/server-sent-events.png`
and `public/social/server-sent-events.zh-CN.png`.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `stream-format` | A response that does not end |
| 2 | `connection-pools` | Under the response: HTTP/1.1, HTTP/2, and HTTP/3 |
| 3 | `buffering-path` | Slow consumers and backpressure |
| 4 | `scale-out` | From one server to a global fleet |
| 5 | `modern-shapes` | Recent developments |
