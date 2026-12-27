// Render the article's 1200 × 630 previews. Run after generate.py from site/.
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const folder = resolve("public/images/personal/animal-domestication");
const serif = pathToFileURL(resolve("node_modules/@fontsource-variable/noto-serif-sc/index.css")).href;
const cards = {
  en: { lang: "en", kicker: "A General History of China", title: "Dogs in Pits,<br>Pigs at the<br>Village Edge" },
  zh: { lang: "zh-CN", kicker: "中国通史", title: "坑里的狗，<br>村边的猪" },
};
const scratch = await mkdtemp(join(tmpdir(), "animal-domestication-cards-"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  for (const [language, { lang, kicker, title }] of Object.entries(cards)) {
    const map = (await readFile(join(folder, `map-${language}.svg`))).toString("base64");
    const html = join(scratch, `card-${language}.html`);
    await writeFile(html, `<!doctype html><html lang="${lang}">
    <head><meta charset="utf-8"><link rel="stylesheet" href="${serif}"><style>
      * { box-sizing: border-box; margin: 0; }
      body { width: 1200px; height: 630px; display: grid; grid-template-columns: 704px 1fr;
        align-items: center; background: #f8f4ea; color: #25211b; }
      .map { position: relative; width: 704px; height: 630px; overflow: hidden; }
      .map img { position: absolute; width: 792px; height: 1012px; left: -46px; top: -137px; }
      .text { height: 630px; padding: 53px 42px 40px; border-left: 6px double #b3a68d;
        display: flex; flex-direction: column; font-family: "Noto Serif SC Variable", serif;
        background: repeating-linear-gradient(90deg, rgba(120, 88, 52, .12) 0 1px, transparent 1px 40px), #f8f4ea; }
      .kicker { color: #a5382b; font-size: 23px; font-weight: 650; }
      h1 { margin-top: 64px; font-size: ${language === "zh" ? 62 : 48}px; line-height: 1.26; font-weight: 700; }
      footer { margin-top: auto; display: flex; align-items: center; justify-content: space-between; }
      .site { color: #665d4f; font-size: 18px; }
      .seal { display: grid; place-items: center; width: 64px; height: 64px; border: 3px solid #a5382b;
        border-radius: 5px; background: #a5382b; box-shadow: inset 0 0 0 2px #f8f0e0;
        color: #f8f0e0; font-size: 40px; font-weight: 700; line-height: 1; }
    </style></head><body>
      <div class="map"><img src="data:image/svg+xml;base64,${map}" alt=""></div>
      <section class="text"><p class="kicker">${kicker}</p><h1>${title}</h1>
      <footer><span class="site">systemcraftlab.com</span><span class="seal">史</span></footer></section>
    </body></html>`);
    await page.goto(pathToFileURL(html).href);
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
    for (const selector of ["h1", ".kicker", ".seal"]) {
      const { nodeId } = await cdp.send("DOM.querySelector", { nodeId: root.nodeId, selector });
      const { fonts } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
      if (!fonts.length || fonts.some(font => !font.isCustomFont || !font.familyName.includes("Noto Serif SC"))) {
        throw new Error(`${lang} ${selector} used an unexpected font: ${JSON.stringify(fonts)}`);
      }
    }
    await cdp.detach();
    await page.screenshot({ path: join(folder, `social-${language}.png`) });
  }
} finally {
  await browser.close();
  await rm(scratch, { recursive: true, force: true });
}
