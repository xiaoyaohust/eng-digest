# Zhou kings and the royal title illustrations

Three original figures in English and Simplified Chinese accompany
`eastern-zhou-kings-and-the-royal-title.md` in History Talks. They are editorial
SVG assets, independent of JavaScript and the site build. Text is outlined into
paths so the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold the 500 and 700 weights of two subsets from Fontsource's
Noto Sans SC 5.3.1 distribution (SIL Open Font License 1.1, see
`../../fonts/OFL.txt`): `noto-sans-sc-chinese-simplified-<weight>-normal.woff2`
and `noto-sans-sc-45-<weight>-normal.woff2`. Subset 45 supplies 繻, the first
character of Xuge, which the simplified Chinese subset lacks.
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/eastern-zhou-kingship/`.

## Sources

- `timeline` follows the *Zuozhuan* (Duke Huan year 5, Duke Xi year 28) and the
  *Shiji* (volumes 4, 5, 15, 40, 43 to 46). The four stages are the author's own.
- `order` sets an ideal model of Western Zhou enfeoffment against relations
  between states in the late fourth century BCE. Mutual recognition lines follow
  the Xuzhou meeting (Wei and Qi, 334 BCE) and the five states of 323 BCE as
  modern scholars usually list them (Wei, Han, Zhao, Yan, Zhongshan). Qi's
  refusal of Zhongshan is in the *Zhanguo ce*, Zhongshan section. Chu's attack on
  Qi after Xuzhou is in *Shiji* volumes 40 and 75. King Wuling's refusal is in
  volume 43. The date of the Wei title, 344 or 334 BCE, is disputed.
- `titles` is the author's summary. The two months of the emperors of 288 BCE
  come from the Qin column of the chronological table in *Shiji* volume 15.
