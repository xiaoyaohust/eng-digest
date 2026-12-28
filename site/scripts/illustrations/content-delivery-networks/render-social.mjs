// Render the series' 1200 × 630 share cards with explicit Simplified Chinese fonts.
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const fontDir = process.argv[2];
if (!fontDir) throw new Error("Usage: node scripts/illustrations/content-delivery-networks/render-social.mjs <font folder>");
const output = fileURLToPath(new URL("../../../public/social/", import.meta.url));
const fonts = await Promise.all([500, 700].map(async weight => {
  const font = await readFile(path.join(fontDir, `noto-sans-sc-chinese-simplified-${weight}-normal.woff2`));
  return `@font-face { font-family: "Noto Sans SC"; font-weight: ${weight};
    src: url(data:font/woff2;base64,${font.toString("base64")}) format("woff2"); }`;
}));

const cards = [
  {
    lang: "en", file: "content-delivery-networks.png", label: "ENGINEERING FIELD NOTES",
    title: "Content Delivery<br>Networks in<br>Production", subtitle: "Routing, shared copies, purges, and misses",
    stages: ["100 requests arrive", "Edge site near visitors", "Origin shield", "1 request at the origin"],
    note: "Copies near readers, one source of truth",
  },
  {
    lang: "zh-CN", file: "content-delivery-networks.zh-CN.png", label: "工程札记",
    title: "内容分发网络<br><span style=\"margin-left:-.5em\">（</span>CDN）的生产实践", subtitle: "路由、共享副本、清除与未命中",
    stages: ["到来 100 个请求", "访客附近的边缘站点", "源站护盾", "源站只收到 1 个"],
    note: "副本在读者身边，事实只有一份",
  },
];

function html(card) {
  const chinese = card.lang === "zh-CN";
  return `<!doctype html><html lang="${card.lang}"><head><meta charset="utf-8"><style>
    ${chinese ? fonts.join("\n") : ""}
    * { box-sizing: border-box; margin: 0; }
    body { width: 1200px; height: 630px; position: relative; overflow: hidden;
      font-family: ${chinese ? '"Noto Sans SC", sans-serif' : '"Helvetica Neue", Arial, sans-serif'};
      font-weight: 500; color: #eef5fb;
      background: radial-gradient(90% 120% at 80% 38%, #113344 0%, #0b1929 55%, #08121f 100%); }
    .grid { position: absolute; inset: 0; opacity: .45;
      background-image: linear-gradient(#17304a 1px, transparent 1px), linear-gradient(90deg, #17304a 1px, transparent 1px);
      background-size: 38px 38px; }
    .bar { position: absolute; width: 336px; height: 6px; background: linear-gradient(90deg, #5ce1cf 86%, #f4b25a 86%); }
    .left { position: absolute; left: 72px; top: 68px; width: 552px; }
    .label { color: #5ce1cf; font-size: ${chinese ? 20 : 16}px; font-weight: 700; letter-spacing: 3px; }
    h1 { margin-top: 76px; font-size: ${chinese ? 56 : 60}px; line-height: ${chinese ? 1.45 : 1.23}; font-weight: 700; }
    .subtitle { margin-top: 30px; color: #b9c7d6; font-size: 25px; }
    .panel { position: absolute; left: 672px; top: 93px; width: 456px; height: 404px; border: 1px solid #38536b;
      border-radius: 22px; background: #0d2133; display: flex; flex-direction: column; align-items: center;
      justify-content: center; gap: 24px; }
    .stage { position: relative; width: 330px; min-height: 51px; display: grid; place-items: center;
      border-radius: 10px; border: 1px solid #3e647c; background: #142f46; font-size: 24px; font-weight: 700; }
    .stage + .stage::before { content: ""; position: absolute; left: calc(50% - 1px); top: -22px;
      height: 17px; width: 2px; background: #5ce1cf; }
    .stage + .stage::after { content: ""; position: absolute; left: calc(50% - 5px); top: -10px;
      width: 0; height: 0; border-top: 7px solid #5ce1cf; border-inline: 5px solid transparent; }
    .stage:first-child { border-color: #b98046; background: #392e2a; color: #f4c77a; }
    .stage:last-of-type { border-color: #5ce1cf; background: #13454c; }
    .note { font-size: 20px; color: #b9c7d6; }
    .site { position: absolute; left: 72px; right: 72px; top: 538px; padding-top: 20px;
      border-top: 1px solid #38536b; color: #b9c7d6; font: 14px ui-monospace, monospace; letter-spacing: 2.5px; }
  </style></head><body>
    <div class="grid"></div><div class="bar"></div>
    <div class="left">
      <div class="label">${card.label}</div><h1>${card.title}</h1><p class="subtitle">${card.subtitle}</p>
    </div>
    <div class="panel">
      ${card.stages.map(stage => `<div class="stage">${stage}</div>`).join("")}
      <p class="note">${card.note}</p>
    </div>
    <div class="site">SYSTEMCRAFTLAB.COM</div>
  </body></html>`;
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("DOM.enable");
  await cdp.send("CSS.enable");
  for (const card of cards) {
    await page.setContent(html(card), { waitUntil: "load" });
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    const problems = await page.evaluate(() => {
      const left = document.querySelector(".left").getBoundingClientRect();
      const panel = document.querySelector(".panel").getBoundingClientRect();
      const footer = document.querySelector(".site").getBoundingClientRect();
      const overflow = [...document.querySelectorAll(".label, h1, .subtitle, .stage, .note")]
        .filter(element => element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1)
        .map(element => `${element.textContent} (${element.scrollWidth}/${element.clientWidth} × ${element.scrollHeight}/${element.clientHeight})`);
      if (left.right >= panel.left) overflow.push("title reaches diagram");
      if (Math.max(left.bottom, panel.bottom) >= footer.top) overflow.push("content reaches footer");
      return overflow;
    });
    if (problems.length) throw new Error(`Text overflow in ${card.file}: ${problems.join(", ")}`);
    if (card.lang === "zh-CN") {
      const { root } = await cdp.send("DOM.getDocument");
      const { nodeIds } = await cdp.send("DOM.querySelectorAll", {
        nodeId: root.nodeId, selector: ".label, h1, .subtitle, .stage, .note",
      });
      for (const nodeId of nodeIds) {
        const { fonts: rendered } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
        if (!rendered.length || rendered.some(font => !font.isCustomFont))
          throw new Error(`Font fallback in ${card.file}`);
      }
    }
    await page.screenshot({ path: path.join(output, card.file) });
    console.log(`public/social/${card.file}`);
  }
} finally {
  await browser.close();
}
