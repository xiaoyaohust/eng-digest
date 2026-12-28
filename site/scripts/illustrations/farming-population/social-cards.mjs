// Render the 1200 × 630 social previews from the original vignette and local fonts.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/farming-population");
const font = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: { lang: "en", series: "A General History of China", section: "Volume I · Chapter 5 · Section 5", title: "Villages<br>Too Heavy<br>to Move" },
  zh: { lang: "zh-CN", series: "中国通史", section: "第一卷 · 第五章 · 第五节", title: "搬不走的<br>村子" },
};

// Houses around open ground, after the plan of Jiangzhai phase I. The front row
// turns its back to the viewer, so its doors face the center and stay hidden.
const house = (x, y, scale, wall = "#c98f5f", door = true) => `<g transform="translate(${x} ${y}) scale(${scale})" stroke="#5a3726" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round">
  <path d="M-30 4V32Q0 41 30 32V4Z" fill="${wall}"/>
  ${door ? '<path d="M-8 36V17Q0 9 8 17V36Z" fill="#4a2f23"/>' : ""}
  <path d="M-42 9Q-20-20 0-40Q20-20 42 9Q0 22-42 9Z" fill="#b98d4c"/>
  <path d="M0-39V12M-7-29Q-20-8-25 9M7-29Q20-8 25 9M-34 0Q0 12 34 0" fill="none" stroke-width="1.5" opacity=".7"/>
</g>`;
const ear = (x, y, turn, scale) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${scale})">
  <path d="M0 190Q-6 90 4 6Q12-52 52-70" fill="none" stroke="#526649" stroke-width="6" stroke-linecap="round"/>
  <path d="M-2 130Q-60 96-84 38Q-32 58 0 104M0 96Q48 70 82 84Q42 88 0 118" fill="#65845a" stroke="#37553d" stroke-width="2.5"/>
  <path d="M8-8Q8-62 50-94Q92-104 104-62Q92-76 74-62Q44-38 32 4Q20 14 8-8Z" fill="#c08a3a" stroke="#785127" stroke-width="2.5"/>
  <path d="M20-10l9 5m-7-20 11 6m-7-21 12 8m-4-23 12 10m1-23 9 12m6-19 5 13" stroke="#f0d29b" stroke-width="4" stroke-linecap="round"/>
</g>`;
const vignette = `<svg viewBox="0 0 596 630" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><pattern id="paper" width="7" height="11" patternUnits="userSpaceOnUse">
    <path d="M1 2h1m2 7h1" stroke="#846c55" opacity=".17"/></pattern></defs>
  <path fill="#eee1c4" d="M0 0h596v630H0z"/><path fill="url(#paper)" d="M0 0h596v630H0z"/>
  <circle cx="452" cy="118" r="62" fill="#e6b98a"/>
  <path fill="#d8d3ac" d="M21 214Q120 158 236 190T430 178T575 206V606H21Z"/>
  <path fill="#c4cfa6" d="M21 262Q150 214 300 236T575 244V606H21Z"/>
  <path d="M40 236q70-30 150-18m190 2q90-22 170 4" fill="none" stroke="#7d8f62" stroke-width="2.5" stroke-linecap="round"/>
  <ellipse cx="318" cy="396" rx="236" ry="150" fill="#dcc79a"/>
  <path d="M100 440C60 330 190 244 330 246C480 248 566 330 550 412C534 500 430 548 322 548" fill="none" stroke="#7f6442" stroke-width="22" stroke-linecap="round"/>
  <path d="M100 440C60 330 190 244 330 246C480 248 566 330 550 412C534 500 430 548 322 548" fill="none" stroke="#a88f63" stroke-width="9" stroke-linecap="round"/>
  <path d="M21 430C70 470 110 520 190 552S300 590 330 606H21Z" fill="#7fa9ad"/>
  <path d="M42 494q24-11 46 0t46 0M58 540q24-11 46 0t46 0t46 0M44 582q24-11 46 0t46 0t46 0t46 0" fill="none" stroke="#dbe8e2" stroke-width="3" stroke-linecap="round"/>
  <ellipse cx="322" cy="402" rx="88" ry="42" fill="#eedfba"/>
  <path d="M308 408l28-10m-28 0 28 10" stroke="#5a3726" stroke-width="5" stroke-linecap="round"/>
  <path d="M322 398Q308 384 322 366Q338 382 322 398Z" fill="#c4562f"/>
  <path d="M324 356q-12-18 2-32t0-34" fill="none" stroke="#8c8371" stroke-width="3" opacity=".55" stroke-linecap="round"/>
  ${house(250, 304, .8)}${house(326, 292, .92, "#bb7f55")}${house(404, 306, .8)}
  ${house(178, 364, .9)}${house(168, 432, .95, "#bb7f55")}
  ${house(470, 362, .9, "#bb7f55")}${house(476, 432, .98)}
  ${house(252, 486, 1.02, "#c98f5f", false)}${house(336, 502, 1.08, "#bb7f55", false)}${house(420, 484, 1.02, "#c98f5f", false)}
  ${ear(110, 132, -7, .95)}${ear(172, 160, 12, .74)}
  <rect x="21" y="22" width="554" height="584" rx="4" fill="none" stroke="#a8906b" stroke-width="2"/>
</svg>`;

const scratch = await mkdtemp(join(tmpdir(), "farming-population-cards-"));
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
