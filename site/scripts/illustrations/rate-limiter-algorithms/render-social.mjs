// Render the 1200x630 share cards for the rate limiter guide.
// Run from site/:  node scripts/illustrations/rate-limiter-algorithms/render-social.mjs
// Writes public/social/rate-limiter-algorithms.png and the .zh-CN.png version.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS).
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "rate-limiter-algorithms.png",
    lang: "en",
    size: 74,
    title: "Rate Limiter:<br>Token Bucket &amp;<br>Sliding Window",
    stat: "4 algorithms, 1 server to many",
    sub: "Coding interview guide in Java and Python",
    refill: "refill at a fixed rate",
    capacity: "capacity 3",
    pass: "pass",
    reject: "reject",
    foot: "No token left, so request 4 is rejected",
  },
  zh: {
    file: "rate-limiter-algorithms.zh-CN.png",
    lang: "zh-CN",
    size: 84,
    title: "限流器<br>令牌桶与<br>滑动窗口",
    stat: "四种算法，从单机到多机",
    sub: "Coding 面试讲解，附 Java 和 Python 解法",
    refill: "按固定速率补充",
    capacity: "容量 3",
    pass: "放行",
    reject: "拒绝",
    foot: "令牌用完，第 4 个请求被拒绝",
  },
};

// A bucket with three tokens above four requests that arrive together. Each token pays for one request.
const diagram = (c) => {
  const text = (x, y, value, size, color, max, anchor = "middle") =>
    `<text class="fit" data-max="${max}" x="${x}" y="${y}" text-anchor="${anchor}" font-size="${size}" font-weight="800" fill="${color}">${value}</text>`;
  const parts = [
    text(236, 22, c.refill, 24, "#ffd166", 300),
    `<path d="M236 34V62" stroke="#ffd166" stroke-width="4"/><path d="M226 60H246L236 74Z" fill="#ffd166"/>`,
    `<path d="M70 72L88 184Q90 196 102 196H370Q382 196 384 184L402 72" fill="#14253a" stroke="#5ce1cf" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>`,
    text(236, 114, c.capacity, 24, "#a9b8cc", 200),
  ];
  for (let i = 0; i < 4; i++) {
    const x = 59 + i * 118, ok = i < 3, color = ok ? "#5ce1cf" : "#ff8a7a";
    if (ok) {
      const token = 146 + i * 90;
      parts.push(`<circle cx="${token}" cy="156" r="24" fill="#ffd166"/><circle cx="${token}" cy="156" r="16" fill="none" stroke="#b98412" stroke-width="3"/>`,
        `<path d="M${token} 200L${x} 246" stroke="#ffd166" stroke-width="3.5" stroke-dasharray="7 6"/>`);
    }
    parts.push(`<rect x="${x - 48}" y="252" width="96" height="100" rx="13" fill="${ok ? "#1f5f63" : "#101b2b"}" stroke="${color}" stroke-width="3"${ok ? "" : ' stroke-dasharray="7 6"'}/>`,
      text(x, 296, i + 1, 36, "#ffffff", 80), text(x, 334, ok ? c.pass : c.reject, 25, ok ? "#d7fbf5" : color, 88));
  }
  return parts.join("\n");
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
  .right { position: absolute; left: 654px; width: 476px; top: 104px; }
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
    <svg width="472" height="360" viewBox="0 0 472 360">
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
