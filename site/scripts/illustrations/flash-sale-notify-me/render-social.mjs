// Render the 1200x630 share cards for the Flash Sale Notify Me design article.
// Run from site/:  node scripts/illustrations/flash-sale-notify-me/render-social.mjs
// Writes public/social/flash-sale-notify-me.png and public/social/flash-sale-notify-me.zh-CN.png.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS); the
// script fails if the browser would fall back to missing-glyph boxes.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "flash-sale-notify-me.png",
    lang: "en",
    title: "Flash Sale<br>Notify Me",
    stat: "10M reminders before 10:00",
    sub: "System design: provider quotas,<br>conditional claims, and a final sweep",
    push: ["Your sale opens at 10:00", "Reminder · you tapped Notify me"],
    rows: [["Email", "T-90 min"], ["SMS", "T-50 min"], ["Push", "T-14 min"]],
    open: "SALE OPENS",
    foot: "Late reminders are worthless",
  },
  zh: {
    file: "flash-sale-notify-me.zh-CN.png",
    lang: "zh-CN",
    title: "秒杀开售提醒<br>系统设计",
    stat: "10:00 前发完 1000 万条",
    sub: "Notify Me：provider 配额倒推、<br>条件写抢占与开售前补扫",
    push: ["10:00 开抢，别错过", "开售提醒 · 你点过 Notify me"],
    rows: [["Email", "提前 90 分钟"], ["SMS", "提前 50 分钟"], ["Push", "提前 14 分钟"]],
    open: "开售",
    foot: "晚到的提醒没有用",
  },
};

// Bars end at the opening. Positions are minutes before 10:00 on a 100-minute axis.
const bars = [
  [90, 50, "#5ce1cf", "#123a3a"],
  [50, 33.3, "#ffd166", "#3a3115"],
  [14, 9.3, "#b79cff", "#2a2150"],
];
const X = (minutesBefore) => 444 - (444 - 74) * (minutesBefore / 90);

const chart = (c) => `
  <g>
    <rect x="8" y="2" width="456" height="92" rx="20" fill="#f4f8fb"/>
    <circle cx="58" cy="48" r="28" fill="#6b4fb3"/>
    <path d="M58 31c-8 0-12 6-12 13v7l-4 6h32l-4-6v-7c0-7-4-13-12-13z M53 60a5 5 0 0 0 10 0z" fill="#fff"/>
    <text class="fit" data-max="350" x="102" y="43" font-size="26" font-weight="800" fill="#142033">${c.push[0]}</text>
    <text class="fit" data-max="350" x="102" y="73" font-size="18.5" fill="#55637a">${c.push[1]}</text>
  </g>
  ${bars.map(([start, dur, stroke, fill], i) => {
    const y = 134 + i * 74, x0 = X(start), x1 = X(start - dur);
    return `<text x="66" y="${y + 33}" text-anchor="end" font-size="23" font-weight="800" fill="${stroke}">${c.rows[i][0]}</text>
      <rect x="${x0}" y="${y}" width="${444 - x0}" height="50" rx="8" fill="${fill}" stroke="${stroke}" stroke-width="2" stroke-dasharray="6 5"/>
      <rect x="${x0}" y="${y}" width="${x1 - x0}" height="50" rx="8" fill="${stroke}"/>
      ${i === 0
        ? `<text class="fit" data-max="${x1 - x0 - 20}" x="${(x0 + x1) / 2}" y="${y + 33}" text-anchor="middle" font-size="22" font-weight="800" fill="#0b1422">${c.rows[i][1]}</text>`
        : `<text class="fit" data-max="${x0 - 84}" x="${x0 - 12}" y="${y + 33}" text-anchor="end" font-size="22" font-weight="800" fill="${stroke}">${c.rows[i][1]}</text>`}`;
  }).join("\n")}
  <line x1="444" y1="116" x2="444" y2="346" stroke="#ef6a5a" stroke-width="4"/>
  <text x="464" y="384" text-anchor="end" font-size="28" font-weight="800" fill="#ff8d7f">10:00 ${c.open}</text>`;

const html = (c) => `<!doctype html>
<html lang="${c.lang}"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body, text { font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", sans-serif; }
  body { width: 1200px; height: 630px; background: #0b1422; }
  .card { position: absolute; inset: 18px; border: 1.5px solid #2a3a52; border-radius: 22px;
    background: radial-gradient(120% 140% at 0% 0%, #17263b 0%, #0f1a2b 55%, #0c1524 100%); overflow: hidden; }
  .left { position: absolute; left: 56px; top: 88px; width: 544px; }
  .brand { color: #a9b8cc; font-size: 21px; font-weight: 700; letter-spacing: 3.5px; }
  .rule { width: 58px; height: 4px; background: #b79cff; border-radius: 2px; margin: 18px 0 24px; }
  h1 { color: #f4f8fb; font-size: ${c.lang === "en" ? 84 : 74}px; line-height: 1.12; font-weight: 800; letter-spacing: -1px; white-space: nowrap; }
  .stat { color: #5ce1cf; font-size: 36px; font-weight: 800; margin-top: 30px; white-space: nowrap; }
  .sub { color: #c9d4e2; font-size: 26px; line-height: 1.42; margin-top: 16px; white-space: nowrap; }
  .divider { position: absolute; left: 624px; top: 70px; bottom: 70px; width: 1.5px; background: #2a3a52; }
  .right { position: absolute; left: 656px; width: 472px; top: 72px; }
  .right svg { display: block; overflow: visible; }
  .foot { margin-top: 20px; text-align: center; color: #f4f8fb; font-size: 22px; font-weight: 700; white-space: nowrap; }
</style></head><body><div class="card">
  <div class="left">
    <div class="brand">SYSTEMCRAFTLAB</div><div class="rule"></div>
    <h1>${c.title}</h1>
    <div class="stat">${c.stat}</div>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="divider"></div>
  <div class="right">
    <svg width="472" height="394" viewBox="0 0 472 394">${chart(c)}</svg>
    <div class="foot">${c.foot}</div>
  </div>
</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
for (const card of Object.values(cards)) {
  await page.setContent(html(card), { waitUntil: "load" });
  const problems = await page.evaluate(() => {
    const overflow = [
      ...[...document.querySelectorAll(".left, .left *, .right, .foot")]
        .filter((el) => el.scrollWidth > el.clientWidth + 1 || el.getBoundingClientRect().bottom > 590).map((el) => el.className || el.tagName),
      ...[...document.querySelectorAll(".fit")]
        .filter((el) => el.getComputedTextLength() > Number(el.dataset.max)).map((el) => el.textContent),
    ];
    // A missing glyph draws the same box for every character.
    const draw = (ch) => {
      const canvas = Object.assign(document.createElement("canvas"), { width: 40, height: 40 });
      const context = canvas.getContext("2d");
      context.font = `30px ${getComputedStyle(document.body).fontFamily}`;
      context.fillText(ch, 2, 32);
      return canvas.toDataURL();
    };
    const chinese = [...new Set(document.body.textContent.match(/[\u3400-\u9fff]/g) ?? [])];
    if (new Set(chinese.map(draw)).size !== chinese.length) overflow.push("missing Chinese glyphs");
    return overflow;
  });
  if (problems.length) throw new Error(`${card.file}: ${problems.join(", ")}`);
  await page.screenshot({ path: path.join(site, "public/social", card.file), clip: { x: 0, y: 0, width: 1200, height: 630 } });
  console.log(`public/social/${card.file}`);
}
await browser.close();
