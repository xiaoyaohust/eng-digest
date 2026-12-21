# Email System design figures

Five original architecture diagrams in English and Simplified Chinese accompany
`src/content/system-design/email-system.md` and its translation. Both language
versions are drawn from one layout in `generate.py`, so figure numbering,
structure, and placement stay identical across languages.

Run from `site/`:

```sh
python3 scripts/illustrations/email-system/generate.py
```

Output goes to `public/images/system-design/email-system/<figure>-{en,zh}.svg`.
Requires Pillow. Labels stay live text that uses the reader's system fonts, as
the site's Mermaid diagrams do. The generator measures every label with Arial
and Menlo metrics from macOS plus the bundled `scripts/fonts/NotoSansSC-Regular.ttf`
for Chinese, adds a safety margin, and fails if any label would overflow its box.

Each SVG has its own light panel, so it stays readable under both site themes.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `architecture` | 3. High-level architecture |
| 2 | `mailbox-storage` | 4. Data model and cache |
| 3 | `delivery-flows` | 6. P0.1 Sending mail |
| 4 | `sync-and-search` | 10. P1.1 Search |
| 5 | `reliability` | 15. Reliability and disaster recovery |
