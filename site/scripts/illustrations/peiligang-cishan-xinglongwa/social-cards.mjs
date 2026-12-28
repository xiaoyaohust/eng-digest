// Render the 1200 × 630 social previews from the original vignette and local fonts.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/peiligang-cishan-xinglongwa");
const font = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: { lang: "en", series: "A General History of China", section: "Volume I · Chapter 6 · Section 1", title: "Grinding<br>Slabs,<br>Deep Pits,<br>Jade Rings" },
  zh: { lang: "zh-CN", series: "中国通史", section: "第一卷 · 第六章 · 第一节", title: "磨盘、深窖<br>与玉玦" },
};

// A hill terrace with a footed slab and roller, a pottery vessel on three
// bird head supports, a jade slit ring, and heads of broomcorn millet.
const panicle = (x, y, turn, scale) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${scale})" fill="none" stroke-linecap="round">
  <path d="M0 210Q-4 110 6 40Q14-10 44-40" stroke="#526649" stroke-width="6"/>
  <path d="M-1 150Q-52 116-78 62Q-30 80 0 122M2 118Q46 88 84 98Q44 106 2 138" fill="#65845a" stroke="#37553d" stroke-width="2.5"/>
  <path d="M10 26Q34 2 34 40M14 10Q48-14 56 30M22-8Q62-32 78 12M32-26Q74-46 98-8M44-40Q82-62 112-34" stroke="#8a6a35" stroke-width="3"/>
  <path d="M34 40v.1M31 26v.1M56 30v.1M53 14v.1M44 4v.1M78 12v.1M74-4v.1M62-14v.1M98-8v.1M90-23v.1M76-33v.1M112-34v.1M99-47v.1M82-50v.1M26 12v.1M34-8v.1M48-24v.1M60-42v.1" stroke="#c08a3a" stroke-width="12"/>
</g>`;
const support = (x, y, flip) => `<path transform="translate(${x} ${y}) scale(${flip} 1)" d="M-14 78Q-20 30-12 10Q-6-10 34-4Q28 12 14 14Q12 40 18 78Z" fill="#a9643f" stroke="#5a3726" stroke-width="3.5" stroke-linejoin="round"/>`;
const vignette = `<svg viewBox="0 0 596 630" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><pattern id="paper" width="7" height="11" patternUnits="userSpaceOnUse">
    <path d="M1 2h1m2 7h1" stroke="#846c55" opacity=".17"/></pattern></defs>
  <path fill="#eee1c4" d="M0 0h596v630H0z"/><path fill="url(#paper)" d="M0 0h596v630H0z"/>
  <path fill="#d8d3ac" d="M21 216L96 150 150 190 232 112 312 188 372 142 452 202 520 160 575 204V606H21Z"/>
  <path d="M96 150l-16 34m16-34 20 30M232 112l-22 42m22-42 26 38M372 142l-16 30m16-30 22 28M520 160l-14 26" fill="none" stroke="#9a946a" stroke-width="2.5" stroke-linecap="round"/>
  <path fill="#c4cfa6" d="M21 268Q150 222 300 246T575 252V606H21Z"/>
  <path fill="#dcc79a" d="M21 372Q160 338 330 352T575 344V606H21Z"/>
  <path d="M46 402q40-10 78-9m300-14q60-8 126-3M60 578q70-9 130-4m216 10q70-8 140-2" fill="none" stroke="#b39a68" stroke-width="2.5" stroke-linecap="round"/>
  ${panicle(98, 176, -6, .92)}${panicle(164, 204, 9, .74)}
  <ellipse cx="386" cy="420" rx="142" ry="17" fill="#b89f6c" opacity=".7"/>
  ${support(386, 338, 1)}
  <path d="M292 180H480L466 342H306Z" fill="#c98f5f" stroke="#5a3726" stroke-width="4" stroke-linejoin="round"/>
  <ellipse cx="386" cy="180" rx="94" ry="17" fill="#8d5a3b" stroke="#5a3726" stroke-width="4"/>
  <path d="M300 226Q386 246 473 226M303 246Q386 266 470 246" fill="none" stroke="#8a5233" stroke-width="3" stroke-dasharray="7 7"/>
  ${support(300, 344, 1)}${support(472, 344, -1)}
  <ellipse cx="216" cy="560" rx="176" ry="15" fill="#b89f6c" opacity=".7"/>
  <path d="M96 508L104 558H134L142 510M290 510L298 558H328L336 508" fill="#a9a08a" stroke="#4b4a40" stroke-width="4" stroke-linejoin="round"/>
  <path d="M48 490Q48 462 86 460H346Q384 462 384 490Q384 516 346 516H86Q48 516 48 490Z" fill="#c2b99f" stroke="#4b4a40" stroke-width="4"/>
  <path d="M84 474Q216 492 348 474" fill="none" stroke="#8b846f" stroke-width="3" stroke-linecap="round"/>
  <rect x="112" y="430" width="204" height="38" rx="19" fill="#d2cab2" stroke="#4b4a40" stroke-width="4"/>
  <path d="M136 442H262" stroke="#eee8d4" stroke-width="4" stroke-linecap="round"/>
  <ellipse cx="484" cy="566" rx="64" ry="10" fill="#b89f6c" opacity=".7"/>
  <path d="M492 456A54 54 0 1 1 476 456L480 490A21 21 0 1 0 489 490Z" fill="#a9c79a" stroke="#3f6349" stroke-width="4" stroke-linejoin="round"/>
  <path d="M442 500Q446 480 462 471" fill="none" stroke="#e5f0d8" stroke-width="5" stroke-linecap="round"/>
  <rect x="21" y="22" width="554" height="584" rx="4" fill="none" stroke="#a8906b" stroke-width="2"/>
</svg>`;

const scratch = await mkdtemp(join(tmpdir(), "peiligang-cards-"));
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
