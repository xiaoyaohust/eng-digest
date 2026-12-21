// Render the 1200x630 share cards for the Email System design article.
// Run from site/:  node scripts/illustrations/email-system/render-social.mjs
// Writes public/social/email-system.png and public/social/email-system.zh-CN.png.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "email-system.png",
    lang: "en",
    title: "Email System<br>Design",
    stat: "40B deliveries/day",
    sub: "Sharded mailboxes, the SMTP 250 OK<br>boundary, and exabyte-scale storage",
    boxes: [
      ["SMTP Inbound", "Edge checks · SPF / DKIM / DMARC"],
      ["Durability boundary", "Spool + Kafka ack, then 250 OK"],
      ["Sharded mailbox", "One user, one local transaction"],
    ],
  },
  zh: {
    file: "email-system.zh-CN.png",
    lang: "zh-CN",
    title: "邮件系统设计",
    stat: "每天 400 亿次投递",
    sub: "按用户分片的邮箱、SMTP 250 OK<br>持久化边界与 EB 级存储",
    boxes: [
      ["SMTP 入站", "边缘检查 · SPF / DKIM / DMARC"],
      ["持久化边界", "spool + Kafka 确认后才回 250 OK"],
      ["邮箱分片", "一个用户，一个本地事务"],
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
  .left { position: absolute; left: 56px; top: 74px; width: 560px; }
  .brand { color: #a9b8cc; font-size: 21px; font-weight: 700; letter-spacing: 3.5px; }
  .rule { width: 58px; height: 4px; background: #5ce1cf; border-radius: 2px; margin: 20px 0 22px; }
  h1 { color: #f4f8fb; font-size: ${c.lang === "en" ? 70 : 72}px; line-height: 1.06; font-weight: 800; letter-spacing: -1px; }
  .stat { color: #5ce1cf; font-size: 42px; font-weight: 800; margin-top: ${c.lang === "en" ? 34 : 40}px; }
  .sub { color: #c9d4e2; font-size: 23px; line-height: 1.42; margin-top: 16px; }
  .divider { position: absolute; left: 640px; top: 78px; bottom: 78px; width: 1.5px; background: #2a3a52; }
  .grid { position: absolute; left: 662px; top: 60px; right: 26px; bottom: 60px;
    background-image: linear-gradient(#1b2a3f 1px, transparent 1px), linear-gradient(90deg, #1b2a3f 1px, transparent 1px);
    background-size: 26px 26px; opacity: .55; }
  .flow { position: absolute; left: 708px; width: 400px; top: 82px; display: flex; flex-direction: column; align-items: center; }
  .box { width: 400px; border: 2px solid #5f7fa6; background: #142640; border-radius: 16px; padding: 18px 16px; text-align: center; }
  .box.hot { border-color: #ef6a5a; background: #3a1d24; }
  .box.ok { border-color: #5ce1cf; background: #123a3a; }
  .box b { display: block; color: #f4f8fb; font-size: 28px; font-weight: 800; }
  .box.hot b { color: #ffb3a8; }
  .box.ok b { color: #8ff0e2; }
  .box span { display: block; color: #c9d4e2; font-size: 19px; margin-top: 7px; }
  .arrow { width: 3px; height: 26px; background: #5ce1cf; position: relative; margin: 4px 0 14px; }
  .arrow::after { content: ""; position: absolute; left: -9px; bottom: -12px; border: 10.5px solid transparent; border-top: 13px solid #5ce1cf; border-bottom: 0; }
</style></head><body><div class="card">
  <div class="left">
    <div class="brand">SYSTEMCRAFTLAB</div><div class="rule"></div>
    <h1>${c.title}</h1>
    <div class="stat">${c.stat}</div>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="divider"></div><div class="grid"></div>
  <div class="flow">
    <div class="box"><b>${c.boxes[0][0]}</b><span>${c.boxes[0][1]}</span></div>
    <div class="arrow"></div>
    <div class="box hot"><b>${c.boxes[1][0]}</b><span>${c.boxes[1][1]}</span></div>
    <div class="arrow"></div>
    <div class="box ok"><b>${c.boxes[2][0]}</b><span>${c.boxes[2][1]}</span></div>
  </div>
</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
for (const card of Object.values(cards)) {
  await page.setContent(html(card), { waitUntil: "load" });
  // Fail loudly if any text block overflows its container.
  const overflow = await page.evaluate(() =>
    [...document.querySelectorAll(".box, .left, .flow")].some((el) => el.scrollWidth > el.clientWidth + 1));
  const flowBottom = await page.evaluate(() => document.querySelector(".flow").getBoundingClientRect().bottom);
  const leftBottom = await page.evaluate(() => document.querySelector(".left").getBoundingClientRect().bottom);
  if (overflow || flowBottom > 590 || leftBottom > 590) throw new Error(`${card.file}: layout overflow`);
  await page.screenshot({ path: path.join(site, "public/social", card.file), clip: { x: 0, y: 0, width: 1200, height: 630 } });
  console.log(`public/social/${card.file}`);
}
await browser.close();
