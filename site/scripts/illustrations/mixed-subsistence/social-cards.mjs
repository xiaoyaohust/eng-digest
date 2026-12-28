// Render the 1200 × 630 social previews from the original vignette and local fonts.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/mixed-subsistence");
const font = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: { lang: "en", series: "A General History of China", section: "Volume I · Chapter 5 · Section 4", title: "Acorns beside<br>the Rice Fields" },
  zh: { lang: "zh-CN", series: "中国通史", section: "第一卷 · 第五章 · 第四节", title: "稻田边的橡子" },
};

const vignette = `<svg viewBox="0 0 596 630" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>
    <pattern id="paper" width="7" height="11" patternUnits="userSpaceOnUse">
      <path d="M1 2h1m2 7h1" stroke="#846c55" opacity=".17"/>
    </pattern>
    <pattern id="shell" width="12" height="9" patternUnits="userSpaceOnUse">
      <path d="M1 4q2 3 5 0m1 4q2-3 5 0" fill="none" stroke="#f3ce9f" stroke-width=".9" opacity=".8"/>
    </pattern>
    <path id="rice-grain" d="M0 0Q10-19 27-17Q19-1 0 0Z"/>
    <g id="rice-head">
      <path d="M4 159Q39 84 58 15" fill="none" stroke="#5d6040" stroke-width="3"/>
      <g fill="#af7b3d" stroke="#785127" stroke-width="1.5">
        <use href="#rice-grain" transform="translate(51 37) rotate(-16)"/>
        <use href="#rice-grain" transform="translate(46 48) rotate(166)"/>
        <use href="#rice-grain" transform="translate(42 59) rotate(11)"/>
        <use href="#rice-grain" transform="translate(38 73) rotate(152)"/>
        <use href="#rice-grain" transform="translate(33 86) rotate(16)"/>
        <use href="#rice-grain" transform="translate(27 100) rotate(150)"/>
        <use href="#rice-grain" transform="translate(20 116) rotate(22)"/>
        <use href="#rice-grain" transform="translate(58 17) rotate(-52) scale(.9)"/>
      </g>
    </g>
    <g id="acorn">
      <path d="M19 52Q19 87 52 111Q85 82 84 48Z" fill="#ad6539" stroke="#633a29" stroke-width="3"/>
      <path d="M11 54Q12 25 48 23Q89 21 92 52Q53 69 11 54Z" fill="#805536" stroke="#633a29" stroke-width="3"/>
      <path d="M11 54Q12 25 48 23Q89 21 92 52Q53 69 11 54Z" fill="url(#shell)"/>
      <path d="M49 24Q52 10 65 5M34 70Q38 86 49 94" fill="none" stroke="#633a29" stroke-width="2.5" stroke-linecap="round"/>
    </g>
  </defs>
  <path fill="#eee1c4" d="M0 0h596v630H0z"/>
  <path fill="url(#paper)" d="M0 0h596v630H0z"/>
  <path fill="#dbe3cb" d="M21 393Q113 327 197 352T357 378Q466 310 575 364v242H21Z"/>
  <path fill="#c9dbd8" d="M21 459Q96 444 157 462T311 456T465 459T575 446v160H21Z"/>
  <circle cx="413" cy="160" r="100" fill="#ecd1a4"/>
  <g fill="none" stroke="#668672" stroke-width="2.4" opacity=".72" stroke-linecap="round">
    <path d="M46 397q100-53 180-17m-178 41q93-35 162-15m169-23q92-46 174-19m-163 53q86-37 164-27"/>
    <path d="M56 474q42-10 83-5m-85 29q36-11 75-5m291-34q67 6 121-6m-58 52 45-3M57 548q37-9 70-2m279 29q61 5 117-8"/>
  </g>
  <g transform="translate(114 94) rotate(-18)">
    <path d="M83 298Q119 208 132 128M88 275Q139 210 201 159M85 274Q22 218 23 170Q49 217 90 237M94 260Q164 235 217 238Q161 251 95 270"
          fill="none" stroke="#526649" stroke-width="6" stroke-linecap="round"/>
    <use href="#rice-head" transform="translate(118 -17) rotate(14) scale(1.12)"/>
    <use href="#rice-head" transform="translate(113 77) rotate(-38) scale(1.02)"/>
    <use href="#rice-head" transform="translate(173 32) rotate(28) scale(.9)"/>
  </g>
  <path d="M429 278Q494 220 490 157Q472 179 458 172Q456 147 433 147Q432 171 414 165Q396 135 375 143Q383 174 363 175Q344 155 326 170Q340 195 363 206Q349 217 346 232Q375 238 396 214Q395 247 429 278Z" fill="#65845a" stroke="#37553d" stroke-width="3"/>
  <path d="M427 257Q415 198 381 171m41 55q30-20 51-49m-61 18-50-14" fill="none" stroke="#37553d" stroke-width="2.5" stroke-linecap="round"/>
  <use href="#acorn" transform="translate(350 252) rotate(-22) scale(1.11)"/>
  <use href="#acorn" transform="translate(457 236) rotate(19) scale(.95)"/>
  <g transform="translate(137 444)" stroke="#2d626c" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">
    <path d="M0 65Q78-15 211 46Q239 38 273 17L265 57L277 91Q236 77 212 68Q79 132 0 65Z" fill="#6a9b9c"/>
    <path d="M16 71Q103 104 211 62Q115 123 66 97Z" fill="#b5cdba" stroke="none"/>
    <path d="M59 35Q86 62 60 91M107 24L134 7Q143 9 151 32M122 52Q151 44 172 51Q158 72 128 77Z" fill="none"/>
    <circle cx="36" cy="59" r="5" fill="#26392e" stroke="none"/>
  </g>
  <rect x="21" y="22" width="554" height="584" rx="4" fill="none" stroke="#a8906b" stroke-width="2"/>
</svg>`;

const scratch = await mkdtemp(join(tmpdir(), "mixed-subsistence-cards-"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  for (const [key, { lang, series, section, title }] of Object.entries(cards)) {
    const file = join(scratch, `card-${key}.html`);
    await writeFile(file, `<!doctype html><html lang="${lang}"><meta charset="utf-8">
      <link rel="stylesheet" href="${font}"><style>
      * { box-sizing: border-box; margin: 0; }
      body { display: grid; grid-template-columns: 596px 604px; width: 1200px; height: 630px;
        background: #f7f1e3; color: #26392e; font-family: "Noto Serif SC Variable", serif; }
      svg { display: block; width: 596px; height: 630px; }
      section { display: flex; flex-direction: column; padding: 43px 46px 38px; border-left: 2px solid #a8906b; }
      .series { color: #883c2d; font-size: 27px; font-weight: 650; }
      .section { margin-top: 16px; font-size: 20px; color: #4d6055; }
      h1 { margin: auto 0; font-size: ${key === "zh" ? 75 : 64}px; line-height: 1.23; font-weight: 700; }
      footer { display: flex; align-items: center; justify-content: space-between; border-top: 1px solid #a8906b;
        padding-top: 16px; font-size: 19px; }
      .seal { background: #883c2d; color: #f7f1e3; width: 58px; height: 58px; display: grid;
        place-items: center; border: 5px double #f7f1e3; border-radius: 7px; font-size: 32px; font-weight: 650; }
      </style><body>${vignette}<section><p class="series">${series}</p><p class="section">${section}</p>
      <h1>${title}</h1><footer>systemcraftlab.com <span class="seal">史</span></footer></section></body></html>`);
    await page.goto(pathToFileURL(file).href);
    await page.evaluate(() => document.fonts.ready);
    const fits = await page.evaluate(() => {
      const heading = document.querySelector("h1");
      const footer = document.querySelector("footer");
      return heading.scrollWidth <= heading.clientWidth &&
        heading.getBoundingClientRect().bottom < footer.getBoundingClientRect().top &&
        document.body.scrollWidth === 1200 && document.body.scrollHeight === 630;
    });
    if (!fits) throw new Error(`${lang} card content overflows`);

    const cdp = await page.context().newCDPSession(page);
    await cdp.send("DOM.enable");
    await cdp.send("CSS.enable");
    const { root } = await cdp.send("DOM.getDocument");
    for (const selector of [".series", ".section", "h1", ".seal"]) {
      const { nodeId } = await cdp.send("DOM.querySelector", { nodeId: root.nodeId, selector });
      const { fonts } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
      if (!fonts.length || fonts.some(({ isCustomFont, familyName }) => !isCustomFont || !familyName.includes("Noto Serif SC"))) {
        throw new Error(`${lang} ${selector} used an unexpected font: ${JSON.stringify(fonts)}`);
      }
    }
    await cdp.detach();
    await page.screenshot({ path: join(folder, `social-${key}.png`) });
  }
} finally {
  await browser.close();
  await rm(scratch, { recursive: true, force: true });
}
