// Render both social images with the site's local Noto Serif SC font.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/hemudu-majiabang");
const font = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: {
    lang: "en",
    series: "A General History of China",
    section: "Volume I · Chapter 6 · Section 3",
    title: ["Timber Posts", "and Paddy", "Banks"],
    place: "Hemudu and Majiabang",
  },
  zh: {
    lang: "zh-CN",
    series: "中国通史",
    section: "第一卷 · 第六章 · 第三节",
    title: ["木桩与田埂"],
    place: "河姆渡与马家浜",
  },
};

const rice = (x, y, scale) => `<g transform="translate(${x} ${y}) scale(${scale})">
  <path d="M0 0q-5-18-20-39M0 0q0-21 5-48M0 0q5-24 25-35M5-48q13-10 22 1M6-44q18-6 24 5"
    fill="none" stroke="#506739" stroke-width="3" stroke-linecap="round"/>
  <path d="M17-49l1 4m4-4 2 5m2-6 2 4m-7 7 2 4m4-3 2 4" stroke="#987240" stroke-width="3"/></g>`;
const riceRows = [
  [321, 477, .48], [354, 473, .5], [385, 469, .53], [421, 464, .53], [454, 460, .54], [484, 456, .54],
  [243, 523, .64], [281, 519, .64], [321, 514, .65], [360, 509, .66], [402, 504, .66], [446, 498, .69],
  [492, 492, .69], [536, 486, .69], [171, 581, .74], [215, 574, .77], [263, 567, .78],
  [314, 561, .81], [368, 556, .82], [424, 550, .82], [476, 544, .86], [532, 538, .9],
].map(([x, y, scale]) => rice(x, y, scale)).join("");
const posts = [119, 167, 250, 319, 391].map((x) => (
  `<path d="M${x} 327v75l8 8 10-9v-76Z" fill="#a67345" stroke="#6f4d31" stroke-width="3"/>`
)).join("");
const planks = Array.from({ length: 13 }, (_, i) => {
  const x = 134 + i * 20;
  return `<path d="M${x} 263v58" stroke="#aa8254" stroke-width="2.5"/>`;
}).join("");

// The raised house above a backwater and the plots below are in a single
// invented view. No individual house reconstruction or field plan is traced.
const scene = `<svg viewBox="0 0 596 630" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><pattern id="paper" width="11" height="9" patternUnits="userSpaceOnUse">
    <path d="M2 1h1m4 6h1" stroke="#846c55" opacity=".18"/></pattern></defs>
  <path fill="#f2e6c9" d="M0 0h596v630H0z"/><path fill="url(#paper)" d="M0 0h596v630H0z"/>
  <circle cx="434" cy="117" r="52" fill="#dca266"/>
  <path fill="#c4c7a1" d="M24 250Q72 204 120 212Q175 118 234 188Q265 156 318 209
    Q368 192 430 220Q489 170 574 213v135H24Z"/>
  <path fill="#aab394" d="M24 275Q80 232 135 256Q204 200 258 248Q328 222 365 262
    Q455 220 574 248V361H24Z"/>
  <path fill="#a8cac2" d="M24 326Q152 348 254 320Q364 294 574 305V605H24Z"/>
  <path fill="none" stroke="#659e99" stroke-width="3" stroke-linecap="round"
    d="M48 365h64m98-9h53m167-6h98M56 423h77m101 6h27m220-58h66M381 409h62m-334-16h87"/>
  <g stroke-linejoin="round">
    ${posts}
    <path d="M115 246h272v84H115Z" fill="#e4c18b" stroke="#684d37" stroke-width="4"/>
    ${planks}
    <path d="M218 272h48v50h-48Z" fill="#6b573e" stroke="#684d37" stroke-width="4"/>
    <path d="M91 326h326v17H91Z" fill="#b78750" stroke="#684d37" stroke-width="4"/>
    <path d="M89 250L244 170l170 73-10 16H102Z" fill="#ab753f" stroke="#684d37" stroke-width="4"/>
    <path d="M119 242l125-62 133 57m-208 4 75-52 88 50m-114-3 26-39 39 38"
      fill="none" stroke="#e0b977" stroke-width="3" stroke-linecap="round"/>
    <path d="M422 389q53 15 111-13-33 34-83 28Z" fill="#a27247" stroke="#684d37" stroke-width="3"/>
    <path d="M467 385l22-37m-1 1 6-13"
      fill="none" stroke="#684d37" stroke-width="5" stroke-linecap="round"/>
  </g>
  <path fill="#bfc59c" stroke="#8b7c51" stroke-width="3"
    d="M24 557Q154 500 264 473Q388 432 574 433V606H24Z"/>
  <path fill="none" stroke="#8b7c51" stroke-width="4"
    d="M24 599q245-78 550-89M87 531q217-42 487-62M295 463l-68 142M446 442l-19 163"/>
  ${riceRows}
  <rect x="22" y="22" width="552" height="584" rx="4" fill="none" stroke="#a8906b" stroke-width="2"/>
</svg>`;

const scratch = await mkdtemp(join(tmpdir(), "hemudu-social-"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  for (const [key, card] of Object.entries(cards)) {
    const file = join(scratch, `card-${key}.html`);
    await writeFile(file, `<!doctype html><html lang="${card.lang}"><meta charset="utf-8">
      <link rel="stylesheet" href="${font}"><style>
      * { box-sizing: border-box; margin: 0; }
      body { display: grid; grid-template-columns: 596px 604px; width: 1200px; height: 630px;
        background: #f7f1e3; color: #26392e; font-family: "Noto Serif SC Variable", serif; }
      svg { display: block; width: 596px; height: 630px; }
      section { display: flex; flex-direction: column; padding: 48px 46px 40px; border-left: 2px solid #a8906b; }
      .series { color: #883c2d; font-size: 27px; font-weight: 650; }
      .section { margin-top: 14px; font-size: 20px; color: #4d6055; }
      .copy { margin: auto 0; }
      h1 { font-size: ${key === "zh" ? 88 : 69}px; line-height: 1.17; font-weight: 700; }
      .place { margin-top: 25px; color: #51634c; font-size: ${key === "zh" ? 35 : 27}px; }
      footer { border-top: 1px solid #a8906b; padding-top: 18px; font-size: 20px; }
      </style><body>${scene}<section><p class="series">${card.series}</p><p class="section">${card.section}</p>
      <div class="copy"><h1>${card.title.join("<br>")}</h1><p class="place">${card.place}</p></div>
      <footer>systemcraftlab.com</footer></section></body></html>`);
    await page.goto(pathToFileURL(file).href);
    await page.evaluate(() => document.fonts.ready);
    const fits = await page.evaluate(() => {
      const copy = document.querySelector(".copy");
      const footer = document.querySelector("footer");
      return copy.scrollWidth <= copy.clientWidth &&
        copy.getBoundingClientRect().bottom < footer.getBoundingClientRect().top &&
        document.body.scrollWidth === 1200 && document.body.scrollHeight === 630;
    });
    if (!fits) throw new Error(`${card.lang} card content overflows`);

    const cdp = await page.context().newCDPSession(page);
    await cdp.send("DOM.enable");
    await cdp.send("CSS.enable");
    const { root } = await cdp.send("DOM.getDocument");
    for (const selector of [".series", ".section", "h1", ".place", "footer"]) {
      const { nodeId } = await cdp.send("DOM.querySelector", { nodeId: root.nodeId, selector });
      const { fonts } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
      if (!fonts.length || fonts.some(({ isCustomFont, familyName }) => !isCustomFont || !familyName.includes("Noto Serif SC"))) {
        throw new Error(`${card.lang} ${selector} used an unexpected font: ${JSON.stringify(fonts)}`);
      }
    }
    await cdp.detach();
    await page.screenshot({ path: join(folder, `social-${key}.png`) });
  }
} finally {
  await browser.close();
  await rm(scratch, { recursive: true, force: true });
}
