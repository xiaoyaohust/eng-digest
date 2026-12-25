// Render the 1200x630 share cards for the RPC, REST, and gRPC field note.
// Run from site/:  node scripts/illustrations/rpc-rest-and-grpc/render-social.mjs
// Writes public/social/rpc-rest-and-grpc.png and public/social/rpc-rest-and-grpc.zh-CN.png.
// The layout follows the WebSocket field note's cards so the series reads as one set.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "rpc-rest-and-grpc.png",
    lang: "en",
    label: "ENGINEERING FIELD NOTES",
    title: "RPC, REST,<br>and gRPC<br>in Production",
    sub: "Unknown outcomes, deadlines, contracts",
    boxes: ["Checkout", "HTTP/2 stream", "Shipping"],
    arrows: ["GetQuote", "750 ms left"],
    cursor: "200, then grpc-status = 0",
  },
  zh: {
    file: "rpc-rest-and-grpc.zh-CN.png",
    lang: "zh-CN",
    label: "工程札记",
    title: "RPC、REST<br>与 gRPC<br>的生产实践",
    sub: "未知结果、截止时间与契约",
    boxes: ["结账服务", "HTTP/2 流", "物流服务"],
    arrows: ["GetQuote", "剩余 750 毫秒"],
    cursor: "200 → grpc-status = 0",
  },
};

const html = (c) => `<!doctype html>
<html lang="${c.lang}"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: 1200px; height: 630px; overflow: hidden; position: relative;
    background: radial-gradient(90% 120% at 80% 40%, #0f2a3d 0%, #0b1726 55%, #08121f 100%);
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, "PingFang SC", "Hiragino Sans GB", sans-serif; }
  .grid { position: absolute; inset: 0; opacity: .35;
    background-image: linear-gradient(#17304a 1px, transparent 1px), linear-gradient(90deg, #17304a 1px, transparent 1px);
    background-size: 38px 38px; }
  .bar { position: absolute; top: 0; left: 0; height: 6px; width: 290px; background: #2ee6cf; }
  .bar2 { position: absolute; top: 0; left: 290px; height: 6px; width: 46px; background: #f4b25a; }
  .left { position: absolute; left: 72px; top: 68px; width: 560px; }
  .label { color: #5ce1cf; font-size: 16px; font-weight: 700; letter-spacing: 3px; }
  h1 { color: #eef5fb; font-size: ${c.lang === "en" ? 70 : 72}px; line-height: 1.06; font-weight: 800;
    letter-spacing: -0.5px; margin-top: 64px; }
  .sub { color: #b9c7d6; font-size: 26px; margin-top: 30px; }
  .foot { position: absolute; left: 72px; right: 72px; top: 538px; border-top: 1px solid #2c4358; }
  .site { position: absolute; left: 72px; top: 560px; color: #b9c7d6; font: 14px ui-monospace, Menlo, monospace; letter-spacing: 2.5px; }
  .panel { position: absolute; left: 672px; top: 92px; width: 456px; height: 402px; border: 1.5px solid #2f4a60;
    border-radius: 22px; background: rgba(13, 30, 46, .85); display: flex; flex-direction: column; align-items: center; padding-top: 28px; }
  .box { width: 230px; height: 60px; border: 1.5px solid #3a5873; background: #12304a; border-radius: 10px;
    color: #f2f7fb; font-size: 24px; font-weight: 750; display: flex; align-items: center; justify-content: center; }
  .box.hot { border-color: #5ce1cf; background: #164a52; }
  .link { position: relative; width: 230px; height: 54px; }
  .link i { position: absolute; left: 114px; top: 2px; bottom: 6px; width: 2px; background: #5ce1cf; }
  .link i::after { content: ""; position: absolute; left: -6px; bottom: -7px; border: 7px solid transparent; border-top: 9px solid #5ce1cf; border-bottom: 0; }
  .link span { position: absolute; left: 136px; top: 15px; white-space: nowrap; color: #b9c7d6; font-size: 16px; }
  .cursor { margin-top: 26px; color: #f4c77a; font: 16px ui-monospace, Menlo, monospace; }
</style></head><body>
  <div class="grid"></div><div class="bar"></div><div class="bar2"></div>
  <div class="left">
    <div class="label">${c.label}</div>
    <h1>${c.title}</h1>
    <div class="sub">${c.sub}</div>
  </div>
  <div class="panel">
    <div class="box">${c.boxes[0]}</div>
    <div class="link"><i></i><span>${c.arrows[0]}</span></div>
    <div class="box">${c.boxes[1]}</div>
    <div class="link"><i></i><span>${c.arrows[1]}</span></div>
    <div class="box hot">${c.boxes[2]}</div>
    <div class="cursor">${c.cursor}</div>
  </div>
  <div class="foot"></div><div class="site">SYSTEMCRAFTLAB.COM</div>
</body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
for (const card of Object.values(cards)) {
  await page.setContent(html(card), { waitUntil: "load" });
  // Fail loudly if text overflows its column or runs into the footer rule.
  const problems = await page.evaluate(() => {
    const out = [];
    const left = document.querySelector(".left").getBoundingClientRect();
    if (left.bottom > 525) out.push(`left column ends at ${left.bottom}`);
    for (const el of document.querySelectorAll(".box, .left, h1"))
      if (el.scrollWidth > el.clientWidth + 1) out.push(`overflow in ${el.className || el.tagName}`);
    const panel = document.querySelector(".panel").getBoundingClientRect();
    for (const el of document.querySelectorAll(".panel *")) {
      const r = el.getBoundingClientRect();
      if (r.right > panel.right - 8 || r.bottom > panel.bottom - 8) out.push(`panel overflow: ${el.textContent}`);
    }
    if (document.querySelector("h1").getBoundingClientRect().right > 640) out.push("title runs into the panel");
    return out;
  });
  if (problems.length) throw new Error(`${card.file}: ${problems.join("; ")}`);
  await page.screenshot({ path: path.join(site, "public/social", card.file), clip: { x: 0, y: 0, width: 1200, height: 630 } });
  console.log(`public/social/${card.file}`);
}
await browser.close();
