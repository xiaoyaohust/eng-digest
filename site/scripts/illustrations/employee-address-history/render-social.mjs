// Render the 1200x630 share cards for the Employee Address History design article.
// Run from site/:  node scripts/illustrations/employee-address-history/render-social.mjs
// Writes public/social/employee-address-history.png and public/social/employee-address-history.zh-CN.png.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "employee-address-history.png",
    lang: "en",
    title: "Employee Address<br>History System<br>Design",
    stat: "Where did they live at t?",
    sub: "Temporal intervals, exclusion constraints,<br>and bitemporal reads",
    timeline: ["A", "gap", "B", "C"],
    query: "t",
    boxes: [
      ["Predecessor lookup", "max valid_from ≤ t, then t &lt; valid_to"],
      ["One transaction per change", "state lock · If-Match · audit · outbox"],
      ["GiST EXCLUDE", "no overlap, enforced by the database"],
    ],
  },
  zh: {
    file: "employee-address-history.zh-CN.png",
    lang: "zh-CN",
    title: "员工地址历史<br>系统设计",
    stat: "此人在时刻 t 住在哪里？",
    sub: "时态区间、排斥约束<br>与双时态查询",
    timeline: ["A", "空洞", "B", "C"],
    query: "t",
    boxes: [
      ["前驱查询", "max valid_from ≤ t，再查 t &lt; valid_to"],
      ["每次修改一个事务", "state 行锁 · If-Match · 审计 · outbox"],
      ["GiST EXCLUDE", "由数据库保证区间不重叠"],
    ],
  },
};

const html = (c) => `<!doctype html>
<html lang="${c.lang}"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: 1200px; height: 630px; background: #0b1422;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", sans-serif; }
  .card { position: absolute; inset: 18px; border: 1.5px solid #2a3a52; border-radius: 22px;
    background: radial-gradient(120% 140% at 0% 0%, #17263b 0%, #0f1a2b 55%, #0c1524 100%); overflow: hidden; }
  .left { position: absolute; left: 56px; top: 64px; width: 560px; }
  .brand { color: #a9b8cc; font-size: 21px; font-weight: 700; letter-spacing: 3.5px; }
  .rule { width: 58px; height: 4px; background: #5ce1cf; border-radius: 2px; margin: 18px 0 20px; }
  h1 { color: #f4f8fb; font-size: ${c.lang === "en" ? 60 : 70}px; line-height: 1.08; font-weight: 800; letter-spacing: -1px; }
  .stat { color: #5ce1cf; font-size: ${c.lang === "en" ? 34 : 36}px; font-weight: 800; margin-top: ${c.lang === "en" ? 26 : 34}px; }
  .sub { color: #c9d4e2; font-size: 23px; line-height: 1.42; margin-top: 14px; }
  .divider { position: absolute; left: 640px; top: 70px; bottom: 70px; width: 1.5px; background: #2a3a52; }
  .grid { position: absolute; left: 662px; top: 52px; right: 26px; bottom: 52px;
    background-image: linear-gradient(#1b2a3f 1px, transparent 1px), linear-gradient(90deg, #1b2a3f 1px, transparent 1px);
    background-size: 26px 26px; opacity: .55; }
  .right { position: absolute; left: 700px; width: 420px; top: 96px; }
  .tl { position: relative; height: 92px; }
  .axis { position: absolute; left: 0; right: 0; top: 66px; height: 2px; background: #5f7fa6; }
  .seg { position: absolute; top: 14px; height: 42px; border-radius: 8px; border: 2px solid #5f7fa6; background: #142640;
    color: #f4f8fb; font-weight: 800; font-size: 20px; display: flex; align-items: center; justify-content: center; }
  .seg.gap { border-style: dashed; background: transparent; color: #8aa0bb; font-weight: 600; font-style: italic; font-size: 17px; }
  .seg.hot { border-color: #ef6a5a; background: #3a1d24; color: #ffb3a8; }
  .seg.open { border-right: 2px dashed #5ce1cf; border-color: #5ce1cf; background: linear-gradient(90deg, #123a3a 60%, rgba(18,58,58,0.1)); color: #8ff0e2; }
  .q { position: absolute; top: 0; bottom: 14px; width: 0; border-left: 2.5px dashed #ffd166; }
  .q span { position: absolute; top: -6px; left: 6px; color: #ffd166; font-weight: 800; font-size: 20px; font-family: ui-monospace, Menlo, monospace; }
  .box { width: 420px; border: 2px solid #5f7fa6; background: #142640; border-radius: 14px; padding: 13px 16px; margin-top: 14px; }
  .box.hot { border-color: #ef6a5a; background: #3a1d24; }
  .box.ok { border-color: #5ce1cf; background: #123a3a; }
  .box b { display: block; color: #f4f8fb; font-size: 24px; font-weight: 800; }
  .box.hot b { color: #ffb3a8; }
  .box.ok b { color: #8ff0e2; }
  .box span { display: block; color: #c9d4e2; font-size: 18px; margin-top: 5px; }
</style></head><body><div class="card">
  <div class="left">
    <div class="brand">SYSTEMCRAFTLAB</div><div class="rule"></div>
    <h1>${c.title}</h1>
    <div class="stat">${c.stat}</div>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="divider"></div><div class="grid"></div>
  <div class="right">
    <div class="tl">
      <div class="axis"></div>
      <div class="seg" style="left:0; width:96px">${c.timeline[0]}</div>
      <div class="seg gap" style="left:102px; width:72px">${c.timeline[1]}</div>
      <div class="seg hot" style="left:180px; width:118px">${c.timeline[2]}</div>
      <div class="seg open" style="left:304px; width:116px">${c.timeline[3]}</div>
      <div class="q" style="left:212px"><span>${c.query}</span></div>
    </div>
    <div class="box"><b>${c.boxes[0][0]}</b><span>${c.boxes[0][1]}</span></div>
    <div class="box hot"><b>${c.boxes[1][0]}</b><span>${c.boxes[1][1]}</span></div>
    <div class="box ok"><b>${c.boxes[2][0]}</b><span>${c.boxes[2][1]}</span></div>
  </div>
</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
for (const card of Object.values(cards)) {
  await page.setContent(html(card), { waitUntil: "load" });
  // Fail loudly if any text block overflows its container or the card.
  const overflow = await page.evaluate(() =>
    [...document.querySelectorAll(".box, .left, .right, .seg")].some((el) => el.scrollWidth > el.clientWidth + 1));
  const rightBottom = await page.evaluate(() => document.querySelector(".right").getBoundingClientRect().bottom);
  const leftBottom = await page.evaluate(() => document.querySelector(".left").getBoundingClientRect().bottom);
  if (overflow || rightBottom > 590 || leftBottom > 590) throw new Error(`${card.file}: layout overflow (${leftBottom}, ${rightBottom})`);
  await page.screenshot({ path: path.join(site, "public/social", card.file), clip: { x: 0, y: 0, width: 1200, height: 630 } });
  console.log(`public/social/${card.file}`);
}
await browser.close();
