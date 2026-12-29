// Render the 1200 × 630 social previews from the original vignette and local fonts.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/jiahu");
const font = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: { lang: "en", series: "A General History of China", section: "Volume I · Chapter 6 · Section 2", title: "Crane Bone<br>Flutes and<br>Tortoise<br>Shells" },
  zh: { lang: "zh-CN", series: "中国通史", section: "第一卷 · 第六章 · 第二节", title: "鹤骨笛<br>与龟甲" },
};

// A red crowned crane in the shallows, a seven hole bone flute mended with
// cord, and a tortoise shell with its pebbles.
const reed = (x, y, scale) => `<g transform="translate(${x} ${y}) scale(${scale})" fill="none" stroke="#5f7d52" stroke-width="5" stroke-linecap="round">
  <path d="M0 0Q4-70-8-150M14 0Q16-80 34-168M28 0Q36-50 62-104M-10 0Q-18-46-40-86"/>
  <path d="M-8-150v-34M34-168v-36" stroke="#8a5a38" stroke-width="12"/></g>`;
const holes = [0, 1, 2, 3, 4, 5, 6].map(i => `<circle cx="${212 + i * 33}" cy="0" r="6.5" fill="#3b2f1f"/>`).join("");
const pebbles = [[452, 556, 13], [482, 566, 10], [508, 552, 12], [468, 580, 9], [532, 570, 9], [500, 583, 8]]
  .map(([x, y, r]) => `<ellipse cx="${x}" cy="${y}" rx="${r}" ry="${r * .8}" fill="#e6dfcd" stroke="#6d6656" stroke-width="3"/>`).join("");
const vignette = `<svg viewBox="0 0 596 630" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><pattern id="paper" width="7" height="11" patternUnits="userSpaceOnUse">
    <path d="M1 2h1m2 7h1" stroke="#846c55" opacity=".17"/></pattern></defs>
  <path fill="#eee1c4" d="M0 0h596v630H0z"/><path fill="url(#paper)" d="M0 0h596v630H0z"/>
  <circle cx="452" cy="116" r="42" fill="#d9a066" opacity=".55"/>
  <path fill="#d5d4ae" d="M21 236Q120 190 236 222T440 204T575 226V606H21Z"/>
  <path fill="#b9d2cf" d="M21 274Q180 258 330 270T575 262V400H21Z"/>
  <path d="M48 300h84m296 -8h96M60 344h58m340 -4h82M330 372h70M176 376h60" stroke="#7fa9ad" stroke-width="3.5" stroke-linecap="round"/>
  <path fill="#dcc79a" d="M21 398Q170 380 320 394T575 388V606H21Z"/>
  ${reed(84, 392, .95)}${reed(494, 386, 1)}
  <g stroke="#3a3a34" stroke-linejoin="round" stroke-linecap="round">
    <path d="M270 262L262 366M262 366l-22 6m22-6 20 5M300 258L322 304 312 368M312 368l-20 5m20-5 22 4" fill="none" stroke-width="6"/>
    <path d="M226 226Q196 254 190 292Q214 284 226 268Q222 290 230 304Q256 280 276 252Z" fill="#33352f" stroke-width="3"/>
    <path d="M216 236Q230 180 296 172Q330 168 346 184Q352 226 316 252Q276 276 226 254Z" fill="#fbf8ee" stroke-width="4"/>
    <path d="M250 232Q284 236 322 206M242 216Q276 216 306 194" fill="none" stroke="#a9a796" stroke-width="3"/>
    <path d="M318 178Q352 160 344 122Q338 92 352 74Q366 60 384 70Q392 78 386 88Q370 90 366 104Q364 122 370 142Q374 186 338 206Z" fill="#33352f" stroke-width="3"/>
    <path d="M352 74Q340 92 344 116Q354 104 362 90Z" fill="#fbf8ee" stroke-width="2"/>
    <path d="M384 72L438 86L386 86Z" fill="#b8a878" stroke-width="3"/>
    <path d="M356 70Q368 54 384 68Q370 74 356 70Z" fill="#b5372a" stroke-width="2"/>
  </g><circle cx="378" cy="78" r="3" fill="#f7f1e3"/>
  <ellipse cx="300" cy="462" rx="214" ry="11" fill="#b89f6c" opacity=".6"/>
  <g transform="translate(-4 442) rotate(-3 300 0)">
    <path d="M84-20Q100-24 124-15H452Q478-24 500-21Q508 0 500 21Q478 24 452 15H124Q100 24 84 20Q78 0 84-20Z" fill="#f4e7c3" stroke="#6b5630" stroke-width="4" stroke-linejoin="round"/>
    <path d="M124-7H440" stroke="#fffaf0" stroke-width="4" stroke-linecap="round"/>${holes}
    <path d="M150-17l6 34m6-34 6 34m6-34 6 34M437-17l5 34m6-34 5 34" stroke="#8d4a30" stroke-width="4" stroke-linecap="round"/>
  </g>
  <ellipse cx="300" cy="590" rx="250" ry="10" fill="#b89f6c" opacity=".5"/>
  <path d="M176 584Q178 500 300 492Q418 500 424 584Q300 604 176 584Z" fill="#c6a868" stroke="#54452a" stroke-width="4" stroke-linejoin="round"/>
  <path d="M260 512H340L362 548L336 580H264L238 548ZM260 512L238 500M340 512L364 501M238 548L184 552M362 548L418 552M264 580L254 592M336 580L346 592" fill="none" stroke="#7b6538" stroke-width="4" stroke-linejoin="round"/>
  <circle cx="198" cy="571" r="5" fill="#3b2f1f"/>${pebbles}
  <rect x="21" y="22" width="554" height="584" rx="4" fill="none" stroke="#a8906b" stroke-width="2"/>
</svg>`;

const scratch = await mkdtemp(join(tmpdir(), "jiahu-cards-"));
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
      h1 { margin: auto 0; font-size: ${key === "zh" ? 88 : 66}px; line-height: 1.23; font-weight: 700; }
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
