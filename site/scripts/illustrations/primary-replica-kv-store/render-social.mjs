// Render the 1200x630 share cards for the Primary-Replica KV Store coding guide.
// Run from site/:  node scripts/illustrations/primary-replica-kv-store/render-social.mjs
// Writes public/social/primary-replica-kv-store.png and the .zh-CN.png version.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS).
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "primary-replica-kv-store.png",
    lang: "en",
    size: 74,
    title: "Primary-<br>Replica<br>KV Store",
    stat: "One class, two roles",
    sub: "Coding interview guide in Java and Python",
    write: "put(k, v)",
    acked: "Acknowledged",
    behind: "Catching up",
    foot: "requiredAcks = 2 of 3 replicas",
  },
  zh: {
    file: "primary-replica-kv-store.zh-CN.png",
    lang: "zh-CN",
    size: 80,
    title: "主从复制<br>KV Store",
    stat: "一个类，两种角色",
    sub: "Coding 面试讲解，附 Java 和 Python 解法",
    write: "put(k, v)",
    acked: "已确认",
    behind: "正在追平",
    foot: "3 个 replica，requiredAcks = 2",
  },
};

// The primary at version 7, two replicas that acknowledged it, and one still at version 5.
const diagram = (c) => `
  <text class="fit" data-max="200" x="236" y="26" text-anchor="middle" font-size="25" font-weight="700" fill="#c9d4e2">${c.write}</text>
  <path d="M236 38V60" stroke="#c9d4e2" stroke-width="4"/><path d="M226 58H246L236 72Z" fill="#c9d4e2"/>
  <rect x="96" y="76" width="280" height="96" rx="16" fill="#1f7d76" stroke="#5ce1cf" stroke-width="2.5"/>
  <text class="fit" data-max="250" x="236" y="116" text-anchor="middle" font-size="30" font-weight="800" fill="#ffffff">PRIMARY</text>
  <text class="fit" data-max="250" x="236" y="152" text-anchor="middle" font-size="28" font-weight="800" fill="#ffd166">v7</text>
  ${[0, 1, 2].map((i) => {
    const x = i * 160, mid = x + 76, ok = i < 2;
    const color = ok ? "#5ce1cf" : "#ffd166";
    return `<path d="M${156 + i * 80} 174L${mid} 238" stroke="${color}" stroke-width="4" ${ok ? "" : 'stroke-dasharray="9 8"'}/>
      <circle cx="${mid}" cy="242" r="7" fill="${color}"/>
      <rect x="${x + 1}" y="250" width="150" height="124" rx="14" fill="${ok ? "#14313a" : "#2e2a1c"}" stroke="${color}" stroke-width="2.5"/>
      <text class="fit" data-max="134" x="${mid}" y="284" text-anchor="middle" font-size="22" font-weight="800" fill="#ffffff">REPLICA</text>
      <text class="fit" data-max="134" x="${mid}" y="322" text-anchor="middle" font-size="30" font-weight="800" fill="${color}">${ok ? "v7" : "v5"}</text>
      <text class="fit" data-max="138" x="${mid}" y="356" text-anchor="middle" font-size="19" font-weight="700" fill="#c9d4e2">${ok ? c.acked : c.behind}</text>`;
  }).join("\n")}`;

const html = (c) => `<!doctype html>
<html lang="${c.lang}"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body, text { font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", sans-serif; }
  body { width: 1200px; height: 630px; background: #0b1422; }
  .card { position: absolute; inset: 18px; border: 1.5px solid #2a3a52; border-radius: 22px;
    background: radial-gradient(120% 140% at 0% 0%, #17263b 0%, #0f1a2b 55%, #0c1524 100%); overflow: hidden; }
  .left { position: absolute; left: 56px; top: 0; bottom: 0; width: 552px; display: flex; flex-direction: column; justify-content: center; }
  .brand { color: #a9b8cc; font-size: 21px; font-weight: 700; letter-spacing: 3.5px; }
  .rule { width: 58px; height: 4px; background: #5ce1cf; border-radius: 2px; margin: 18px 0 24px; }
  h1 { color: #f4f8fb; font-size: ${c.size}px; line-height: 1.12; font-weight: 800; letter-spacing: -1px; white-space: nowrap; }
  .stat { color: #5ce1cf; font-size: 33px; font-weight: 800; margin-top: 30px; white-space: nowrap; }
  .sub { color: #c9d4e2; font-size: 25px; line-height: 1.42; margin-top: 14px; white-space: nowrap; }
  .divider { position: absolute; left: 624px; top: 70px; bottom: 70px; width: 1.5px; background: #2a3a52; }
  .right { position: absolute; left: 654px; width: 476px; top: 84px; }
  .right svg { display: block; overflow: visible; }
  .foot { margin-top: 24px; text-align: center; color: #f4f8fb; font-size: 23px; font-weight: 700; white-space: nowrap; }
</style></head><body><div class="card">
  <div class="left">
    <div class="brand">SYSTEMCRAFTLAB</div><div class="rule"></div>
    <h1>${c.title}</h1>
    <div class="stat">${c.stat}</div>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="divider"></div>
  <div class="right">
    <svg width="472" height="384" viewBox="0 0 472 384">
      ${diagram(c)}
    </svg>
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
        .filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.className || el.tagName),
      ...[...document.querySelectorAll(".left > *, .foot")]
        .filter((el) => el.getBoundingClientRect().bottom > 590 || el.getBoundingClientRect().top < 40).map((el) => el.className || el.tagName),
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
