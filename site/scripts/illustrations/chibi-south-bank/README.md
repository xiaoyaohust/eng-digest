# Cao Cao, Jiangling, and Red Cliffs illustrations

Three original figures in English and Simplified Chinese accompany
`cao-cao-red-cliffs-and-the-south-bank.md` in History Talks. They are editorial
SVG assets, independent of JavaScript and the site build. Text is outlined into
paths so the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/chibi-south-bank/`.

## Sources

- `control` and `routes` are schematic maps on a simple longitude and latitude
  grid. River courses are modern and approximate. Commandery status follows
  *Records of the Three Kingdoms* volumes 1, 32, 39, 47, and 54 and
  *Comprehensive Mirror* volume 65: Cao's garrisons in Nanyang and Nan, Wen Pin
  and Liu Qi both titled governor of Jiangxia, and no recorded northern
  garrison in the four commanderies south of the river, which Liu Ba was sent
  to win over. Xiangyang is shown inside Nan commandery because the *Book of
  Jin* geography treatise dates the new Xiangyang commandery to after Cao took
  the province. Red Cliffs is placed at the common identification near modern
  Chibi city in Hubei, and Baqiu at modern Yueyang. Wetland ovals are
  qualitative, after Tan Qixiang and Zhang Xiugui, *Journal of Fudan
  University* 1982, no. 2, who date the growth of the Poyang and Dongting lake
  surfaces to after the Han. Dashed shores show modern lakes.
- `choices` sets Jia Xu's advice (volume 10) against Pei Songzhi's note on it
  and Zhou Yu's prewar assessment (volume 54). Cell wording is the author's
  summary.
