# Fu Jian and Murong Chong illustrations

Three original figures in English and Simplified Chinese accompany
`fu-jian-and-murong-chong.md` in History Talks. They are editorial SVG assets,
independent of JavaScript and the site build. Text is outlined into paths so
the figures render the same without an installed CJK font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The folder must hold `noto-sans-sc-chinese-simplified-500-normal.woff2` and
`noto-sans-sc-chinese-simplified-700-normal.woff2` from Fontsource's Noto Sans
SC 5.3.1 distribution (SIL Open Font License 1.1, see `../../fonts/OFL.txt`):
https://cdn.jsdelivr.net/npm/@fontsource/noto-sans-sc@5.3.1/files/
The fonts are not committed. Output goes to
`site/public/images/personal/fu-jian-murong-chong/`. The subset font lacks a few
rare characters, so the figures write Hezhou for the garrison at Fuhan.

## Sources

- `timeline` follows the *Book of Jin*, volumes 111, 113, 114, and 116, and the
  *Comprehensive Mirror*, volumes 102 to 106. The year of Wang Meng's
  remonstrance is not recorded and is shown as before his death in 375. Months
  for 385 and 386 follow the *Comprehensive Mirror*.
- `settlement` is a schematic, not a map. The forty thousand Xianbei
  households (370), the eastern households (one hundred thousand in the *Book
  of Jin*, one hundred fifty thousand in the *Comprehensive Mirror*), the
  Wuhuan at Pingyi and Beidi, the dispersal of one hundred fifty thousand Di
  households in 380, and Zhao Zheng's song come from *Book of Jin* volume 113
  and *Comprehensive Mirror* volumes 102 to 104. The figure of over one hundred
  thousand Qiang and others joining Yao Chang is from *Comprehensive Mirror*
  volume 105.
- `layers` separates what the two histories record, interpretations discussed
  in the essay (including Zhu Shaohou, *Zhongyuan Culture Research* 2018, no.
  4), and themes common in modern fiction.
