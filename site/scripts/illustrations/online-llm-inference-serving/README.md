# LLM inference serving figures

Six original diagrams in English and Simplified Chinese accompany
`src/content/system-design/online-llm-inference-serving.md` and its translation.
Both languages are drawn from one layout in `generate.mjs`, so structure and
placement stay identical.

Run from `site/`:

```sh
node scripts/illustrations/online-llm-inference-serving/generate.mjs
node scripts/illustrations/online-llm-inference-serving/render-social.mjs
```

SVGs go to `public/images/system-design/online-llm-inference-serving/<figure>-{en,zh}.svg`,
and the 1200x630 share cards go to `public/social/online-llm-inference-serving{,.zh-CN}.png`.
The generator needs Python with `fonttools` and `brotli` to embed a Noto Sans SC
subset in the Chinese files (set `PYTHON` to use a virtual environment). It fails
if a label would leave its box. The share card script needs a macOS Chinese font.

| Figure | File | Article section |
| --- | --- | --- |
| 1 | `architecture` | The design in one picture |
| 2 | `generation` | How a GPU runs a language model |
| 3 | `dataflow` | One streaming request, step by step |
| 4 | `fencing` | P0.2 |
| 5 | `failures` | P0.3 |
| 6 | `admission` | P0.4 |
