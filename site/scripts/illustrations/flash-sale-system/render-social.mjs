// Render the 1200x630 share cards for the Flash Sale system design article.
// Run from site/:  node scripts/illustrations/flash-sale-system/render-social.mjs
// Writes public/social/flash-sale-system.png and public/social/flash-sale-system.zh-CN.png.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "flash-sale-system.png",
    lang: "en",
    title: "Flash Sale<br>System Design",
    stat: "2.5M buyers, 10,000 units",
    sub: "Traffic funnels, Redis gates,<br>and hot-row batching",
    layers: [
      ["1M RPS", "clicks at opening"],
      ["50K RPS", "after the waiting room"],
      ["Redis gate", "rejects quickly"],
      ["PostgreSQL", "decides who bought"],
    ],
    foot: "200 orders per row lock · zero oversell",
  },
  zh: {
    file: "flash-sale-system.zh-CN.png",
    lang: "zh-CN",
    title: "秒杀系统设计",
    stat: "250 万人抢 1 万件",
    sub: "流量漏斗、Redis 闸门<br>与热点行批量提交",
    layers: [
      ["1M RPS", "开抢瞬间的点击"],
      ["50K RPS", "经过 waiting room"],
      ["Redis 闸门", "负责快速拒绝"],
      ["PostgreSQL", "判定谁买到"],
    ],
    foot: "每次行锁提交 200 单 · 绝不超卖",
  },
};

// Funnel layers: [top width, bottom width, stroke, fill, text].
const shape = [
  [470, 408, "#5f7fa6", "#142640", "#f4f8fb"],
  [400, 338, "#5ce1cf", "#123a3a", "#8ff0e2"],
  [330, 268, "#ffd166", "#3a3115", "#ffe3a0"],
  [260, 216, "#ef6a5a", "#3a1d24", "#ffb3a8"],
];

const funnel = (c) => shape.map(([top, bottom, stroke, fill, text], i) => {
  const y = i * 98, h = 88, cx = 236;
  const points = [[cx - top / 2, y], [cx + top / 2, y], [cx + bottom / 2, y + h], [cx - bottom / 2, y + h]]
    .map((p) => p.join(",")).join(" ");
  return `<polygon points="${points}" fill="${fill}" stroke="${stroke}" stroke-width="2.5" stroke-linejoin="round"/>
    <text class="fit" data-max="${bottom - 14}" x="${cx}" y="${y + 40}" text-anchor="middle" font-size="29" font-weight="800" fill="${text}">${c.layers[i][0]}</text>
    <text class="fit" data-max="${bottom - 14}" x="${cx}" y="${y + 68}" text-anchor="middle" font-size="19" fill="#c9d4e2">${c.layers[i][1]}</text>`;
}).join("\n");

const html = (c) => `<!doctype html>
<html lang="${c.lang}"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body, text { font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", sans-serif; }
  body { width: 1200px; height: 630px; background: #0b1422; }
  .card { position: absolute; inset: 18px; border: 1.5px solid #2a3a52; border-radius: 22px;
    background: radial-gradient(120% 140% at 0% 0%, #17263b 0%, #0f1a2b 55%, #0c1524 100%); overflow: hidden; }
  .left { position: absolute; left: 56px; top: ${c.lang === "en" ? 84 : 118}px; width: 540px; }
  .brand { color: #a9b8cc; font-size: 21px; font-weight: 700; letter-spacing: 3.5px; }
  .rule { width: 58px; height: 4px; background: #5ce1cf; border-radius: 2px; margin: 18px 0 24px; }
  h1 { color: #f4f8fb; font-size: ${c.lang === "en" ? 72 : 80}px; line-height: 1.08; font-weight: 800; letter-spacing: -1px; white-space: nowrap; }
  .stat { color: #5ce1cf; font-size: 36px; font-weight: 800; margin-top: 32px; }
  .sub { color: #c9d4e2; font-size: 26px; line-height: 1.42; margin-top: 16px; }
  .divider { position: absolute; left: 624px; top: 70px; bottom: 70px; width: 1.5px; background: #2a3a52; }
  .grid { position: absolute; left: 640px; top: 44px; right: 26px; bottom: 44px;
    background-image: linear-gradient(#1b2a3f 1px, transparent 1px), linear-gradient(90deg, #1b2a3f 1px, transparent 1px);
    background-size: 26px 26px; opacity: .55; }
  .right { position: absolute; left: 652px; width: 472px; top: 74px; }
  .right svg { display: block; overflow: visible; }
  .foot { margin-top: 24px; text-align: center; color: #f4f8fb; font-size: 21px; font-weight: 700; white-space: nowrap; }
</style></head><body><div class="card">
  <div class="left">
    <div class="brand">SYSTEMCRAFTLAB</div><div class="rule"></div>
    <h1>${c.title}</h1>
    <div class="stat">${c.stat}</div>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="divider"></div><div class="grid"></div>
  <div class="right">
    <svg width="472" height="384" viewBox="0 0 472 384">${funnel(c)}</svg>
    <div class="foot">${c.foot}</div>
  </div>
</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
for (const card of Object.values(cards)) {
  await page.setContent(html(card), { waitUntil: "load" });
  // Fail loudly if any text overflows its container, its funnel layer, or the card.
  const problems = await page.evaluate(() => [
    ...[...document.querySelectorAll(".left, .left *, .right, .foot")]
      .filter((el) => el.scrollWidth > el.clientWidth + 1 || el.getBoundingClientRect().bottom > 590).map((el) => el.className || el.tagName),
    ...[...document.querySelectorAll(".fit")]
      .filter((el) => el.getComputedTextLength() > Number(el.dataset.max)).map((el) => el.textContent),
  ]);
  if (problems.length) throw new Error(`${card.file}: layout overflow: ${problems.join(", ")}`);
  await page.screenshot({ path: path.join(site, "public/social", card.file), clip: { x: 0, y: 0, width: 1200, height: 630 } });
  console.log(`public/social/${card.file}`);
}
await browser.close();
