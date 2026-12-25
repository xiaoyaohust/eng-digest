// Render the 1200x630 social preview cards for the essay on the formation of
// millet farming in the Yellow River basin. Run from site/ after generate.py:
//   node scripts/illustrations/millet-origins/social-cards.mjs
// The cards crop the site map figure and set the title in the site's serif.
import { readFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "playwright";

const site = process.cwd();
const folder = path.join(site, "public/images/personal/millet-origins");
const serif = path.join(site, "node_modules/@fontsource-variable/noto-serif-sc/index.css");
const cards = {
  en: { kicker: "A General History of China", title: "One Grain of Millet in the Loess: How Wild Grasses Became Crops", size: 42 },
  zh: { kicker: "中国通史", title: "黄土里的<br>一粒黍：<br>野草怎样<br>变成庄稼", size: 50 },
};
// The whole map panel of the 720x900 site figure, scaled to the card height.
const crop = { x: 30, y: 122, width: 660, height: 594 };

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
for (const [lang, card] of Object.entries(cards)) {
  const svg = readFileSync(path.join(folder, `map-${lang}.svg`)).toString("base64");
  const scale = 630 / crop.height;
  const figureWidth = Math.round(crop.width * scale);
  await page.setContent(`<!doctype html><html lang="${lang === "zh" ? "zh-CN" : "en"}"><head><link rel="stylesheet" href="file://${serif}"><style>
    * { box-sizing: border-box; margin: 0; }
    body { display: flex; width: 1200px; height: 630px; overflow: hidden; background: #f8f4ea; }
    .figure { position: relative; flex: none; width: ${figureWidth}px; height: 630px; overflow: hidden; background: #d6e6e8; }
    .figure img { position: absolute; width: ${720 * scale}px; height: ${900 * scale}px; left: ${-crop.x * scale}px; top: ${-crop.y * scale}px; }
    .text { display: flex; flex: 1; flex-direction: column; padding: 48px 40px 42px 42px; border-left: 6px double #b3a68d;
      background: repeating-linear-gradient(90deg, rgba(120, 88, 52, .12) 0 1px, transparent 1px 40px), #f8f4ea; color: #25211b; font-family: "Noto Serif SC Variable", serif; }
    .kicker { margin-bottom: 24px; color: #a5382b; font-size: 22px; font-weight: 600; }
    h1 { flex: 1; font-size: ${card.size}px; font-weight: 700; line-height: ${lang === "zh" ? 1.36 : 1.2}; }
    .foot { display: flex; align-items: center; justify-content: space-between; }
    .site { color: #665d4f; font-size: 18px; }
    .seal { display: grid; width: 66px; height: 66px; border: 3px solid #a5382b; border-radius: 5px; background: #a5382b; box-shadow: inset 0 0 0 2px #f8f0e0; color: #f8f0e0; font-size: 42px; font-weight: 700; line-height: 1; place-items: center; }
  </style></head><body>
    <div class="figure"><img src="data:image/svg+xml;base64,${svg}" alt=""></div>
    <div class="text"><p class="kicker">${card.kicker}</p><h1>${card.title}</h1><div class="foot"><span class="site">systemcraftlab.com</span><span class="seal">史</span></div></div>
  </body></html>`, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  const overflow = await page.evaluate(() => { const h = document.querySelector("h1"); return h.scrollHeight > h.clientHeight + 1 || h.scrollWidth > h.clientWidth + 1 || document.body.scrollWidth > 1200; });
  if (overflow) throw new Error(`${lang} title overflows the card`);
  await page.screenshot({ path: path.join(folder, `social-${lang}.png`) });
}
await browser.close();
