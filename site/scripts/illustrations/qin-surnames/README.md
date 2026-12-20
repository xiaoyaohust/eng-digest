# Qin and Han surname illustrations

Three original figures in English and Simplified Chinese accompany
`ying-zheng-or-zhao-zheng.md` in History Talks. They are editorial SVG assets,
independent of JavaScript and the site build. Text is outlined into paths so
the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/qin-surnames/`.

## Sources

- `lineage` follows the genealogy in the Basic Annals of Qin of the *Shiji*:
  Feilian's sons Elai and Jisheng, Zaofu's fief at Zhaocheng, and the sentence
  that the Qin line took the Zhao name through Zaofu's favor. Some generations
  are grouped or omitted as labeled.
- `documents` quotes the recording formulas collected in Qi Meng, "From zu X
  shi to xing X shi", *Journal of Sun Yatsen University (Social Science
  Edition)* 2021, no. 1: Liye slip 8.1555 (zu Wang shi), Zhangjiashan case
  three dated Gaozu year ten (zu Tian shi), and Jianshui Jinguan 73EJT28:63
  dated Ganlu year two (xing Le shi). The first two rows come from Gu Yanwu's
  *Rizhilu* volume 23 and his essay *On the Origins of Surnames*.
- `contemporaries` uses the birth date in the Basic Annals of the First
  Emperor, Xiang Yu's age of twenty four at the 209 BCE rising, and the two
  traditional dates for Liu Bang (Huangfu Mi in the *Jijie* commentary, 256
  BCE, and Chen Zan's note on the *Book of Han*, 247 BCE).
