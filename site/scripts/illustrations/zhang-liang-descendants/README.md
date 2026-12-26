# Descendants of Zhang Liang illustrations

Three original figures in English and Simplified Chinese accompany
`zhang-liang-descendants.md` in History Talks. They are editorial SVG assets,
independent of JavaScript and the site build. Text is outlined into paths so
the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/zhang-liang-descendants/`. The subset font lacks
two variant characters, so the figures write 辟强 and 皓.

The 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/zhang-liang-descendants/social-cards.mjs`. They
crop the two columns of the `lineages` figure.

## Sources

The article's reference list covers every date and quotation.

- `trajectory`: the *Book of Han* biography puts Zhang Liang's death six years
  after Gaozu's (189 BCE). Both tables of ministers put it in the second year of
  Empress Lü (186 BCE). The exemption of Zhang Qianqiu follows the table, which
  dates it to Yuankang 4 (62 BCE). The annals of Emperor Xuan record the general
  exemption under Yuankang 1.
- `lineages` numbers generations by the popular count. Zhang Hao's birth in
  50 CE is derived from his death in 132 at the age of eighty three.
- `texts` quotes each book's own wording. The Yuan and Ming name lists come
  from *Lishi zhenxian tidao tongjian* 18 and *Han tianshi shijia* 2.
