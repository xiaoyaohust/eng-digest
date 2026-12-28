// Render the 1200x630 share cards for the thread-safe HashMap path store guide.
// Run from site/:  node scripts/illustrations/thread-safe-hashmap-path-store/render-social.mjs
// Writes public/social/thread-safe-hashmap-path-store.png and the .zh-CN.png version.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS).
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "thread-safe-hashmap-path-store.png",
    lang: "en",
    size: 74,
    title: "Thread-Safe<br>HashMap<br>Path Store",
    stat: "Many threads, many paths",
    sub: "Coding interview guide in Java and Python",
    stripe: "Stripe",
    foot: "Same path, one winner",
  },
  zh: {
    file: "thread-safe-hashmap-path-store.zh-CN.png",
    lang: "zh-CN",
    size: 80,
    title: "线程安全的<br>HashMap<br>路径存储",
    stat: "多线程与大数据量",
    sub: "Coding 面试讲解，附 Java 和 Python 解法",
    stripe: "分段锁",
    foot: "同一条路径，只有一个成功",
  },
};

// Three creates, four lock stripes, one map. /x hashes to stripe 1 and /a to stripe 2, as in Figure 1.
const diagram = (c) => {
  const creates = [["/x/y", "true", "#5ce1cf", 1], ["/a/b", "true", "#7ee2a0", 2], ["/a/b", "false", "#ffd166", 2]];
  const stripes = ["#4a5b74", "#5ce1cf", "#7ee2a0", "#4a5b74"];
  return `
  ${creates.map(([path, result, color, stripe], i) => {
    const x = i * 164, mid = x + 72, end = stripe * 122 + 53 + (stripe === 2 ? (i === 1 ? -14 : 14) : 0);
    return `<rect x="${x + 1}" y="2" width="142" height="86" rx="14" fill="#14253a" stroke="${color}" stroke-width="2.5"/>
      <text class="fit" data-max="126" x="${mid}" y="40" text-anchor="middle" font-size="29" font-weight="800" fill="#ffffff">${path}</text>
      <text class="fit" data-max="126" x="${mid}" y="74" text-anchor="middle" font-size="24" font-weight="800" fill="${color}">${result}</text>
      <path d="M${mid} 92L${end} 148" stroke="${color}" stroke-width="4"/><circle cx="${end}" cy="150" r="6" fill="${color}"/>`;
  }).join("\n")}
  ${stripes.map((color, k) => `<rect x="${k * 122 + 1}" y="156" width="104" height="78" rx="12" fill="${k === 1 || k === 2 ? "#1f5f63" : "#152236"}" stroke="${color}" stroke-width="2.5"/>
      <text class="fit" data-max="94" x="${k * 122 + 53}" y="187" text-anchor="middle" font-size="21" font-weight="700" fill="#c9d4e2">${c.stripe}</text>
      <text class="fit" data-max="94" x="${k * 122 + 53}" y="221" text-anchor="middle" font-size="27" font-weight="800" fill="#ffffff">${k}</text>`).join("\n")}
  ${[1, 2].map((k) => `<path d="M${k * 122 + 53} 238V276" stroke="${stripes[k]}" stroke-width="4"/><path d="M${k * 122 + 43} 274H${k * 122 + 63}L${k * 122 + 53} 288Z" fill="${stripes[k]}"/>`).join("\n")}
  <rect x="1" y="292" width="470" height="84" rx="16" fill="#1f7d76" stroke="#5ce1cf" stroke-width="2.5"/>
  <text class="fit" data-max="440" x="236" y="344" text-anchor="middle" font-size="31" font-weight="800" fill="#ffffff">ConcurrentHashMap</text>`;
};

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
