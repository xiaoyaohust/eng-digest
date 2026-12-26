// Render the 1200x630 share cards for the Hospital Appointment Booking API coding guide.
// Run from site/:  node scripts/illustrations/hospital-appointment-booking-api/render-social.mjs
// Writes public/social/hospital-appointment-booking-api.png and the .zh-CN.png version.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS).
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "hospital-appointment-booking-api.png",
    lang: "en",
    size: 70,
    title: "Hospital<br>Appointment<br>Booking API",
    stat: "One counter per doctor and date",
    sub: "Coding interview guide in Java and Python",
    day: "D0001 · 2026-03-02",
    taken: "Taken",
    next: "Next",
    foot: "Two patients never get the same slot",
  },
  zh: {
    file: "hospital-appointment-booking-api.zh-CN.png",
    lang: "zh-CN",
    size: 84,
    title: "医院预约 API",
    stat: "每个医生每天只用一个计数器",
    sub: "Coding 面试讲解，附 Java 和 Python 解法",
    day: "D0001 · 2026-03-02",
    taken: "已预约",
    next: "下一个",
    foot: "两位患者不会订到同一个时间段",
  },
};

const CURSOR = 3;
const grid = (c) => Array.from({ length: 12 }, (_, i) => {
  const x = (i % 3) * 160, y = 56 + Math.floor(i / 3) * 84;
  const minutes = 9 * 60 + i * 15;
  const time = `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
  const [fill, stroke, ink] = i < CURSOR ? ["#1f7d76", "#5ce1cf", "#ffffff"]
    : i === CURSOR ? ["#ffd166", "#ffd166", "#142033"] : ["#121f33", "#3a4d69", "#a9b8cc"];
  const label = i < CURSOR ? c.taken : i === CURSOR ? c.next : "";
  return `<rect x="${x + 1}" y="${y}" width="150" height="74" rx="12" fill="${fill}" stroke="${stroke}" stroke-width="2"/>
    <text x="${x + 76}" y="${y + (label ? 34 : 46)}" text-anchor="middle" font-size="26" font-weight="800" fill="${ink}">${time}</text>
    ${label && `<text class="fit" data-max="134" x="${x + 76}" y="${y + 60}" text-anchor="middle" font-size="19" font-weight="700" fill="${ink}">${label}</text>`}`;
}).join("\n");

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
      <text class="fit" data-max="460" x="236" y="30" text-anchor="middle" font-size="25" font-weight="700" fill="#c9d4e2">${c.day}</text>
      ${grid(c)}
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
