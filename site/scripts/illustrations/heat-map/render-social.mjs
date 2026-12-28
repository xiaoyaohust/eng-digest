// Render the 1200x630 share cards for the Heat Map system design article.
// Run from site/:  node scripts/illustrations/heat-map/render-social.mjs
// The Chinese card needs a macOS Chinese font and fails if any glyph would fall back.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const cards = [{
  lang: "en", suffix: "", label: "SYSTEM DESIGN",
  title: "Heat Map<br>System Design",
  description: "Stream 600K events a second into H3 cells.<br>Never scan a raw event to draw the map.",
  stats: [["10B", "EVENTS PER DAY"], ["&lt; 500 ms", "QUERY P99"], ["2 to 10 s", "FRESHNESS"]],
  levels: [["r11", "1 min"], ["r9", "5 min"], ["r7", "1 hour"], ["r5", "1 day"]]
}, {
  lang: "zh-CN", suffix: ".zh-CN", label: "系统设计",
  title: "Heat Map<br>系统设计",
  description: "每秒 60 万条事件汇总进 H3 cell，<br>画地图时从不扫描原始事件。",
  stats: [["100 亿", "每天事件数"], ["&lt; 500 ms", "查询 P99"], ["2 到 10 秒", "数据新鲜度"]],
  levels: [["r11", "1 分钟"], ["r9", "5 分钟"], ["r7", "1 小时"], ["r5", "1 天"]]
}];

const ramp = ["#234a7d", "#2f7f95", "#4fae8a", "#a9cf5c", "#f2d250", "#f39a3d", "#e8503f"];
const hexagons = () => {
  const r = 25, dx = r * Math.sqrt(3), out = [];
  for (let row = -1; row < 11; row++) for (let col = -1; col < 11; col++) {
    const cx = col * dx + (row % 2 ? dx / 2 : 0), cy = 12 + row * r * 1.5;
    const bump = (a, b, s) => Math.exp(-((cx - a) ** 2 + (cy - b) ** 2) / (2 * s * s));
    const value = Math.min(1, bump(165, 205, 62) + 0.72 * bump(318, 92, 44) + 0.3 * bump(60, 60, 40) + 0.05);
    const points = [0, 1, 2, 3, 4, 5].map(i => {
      const a = Math.PI / 180 * (60 * i - 90);
      return `${(cx + (r - 1.6) * Math.cos(a)).toFixed(1)},${(cy + (r - 1.6) * Math.sin(a)).toFixed(1)}`;
    });
    out.push(`<polygon points="${points.join(" ")}" fill="${ramp[Math.min(6, Math.floor(value * 7))]}" fill-opacity="${(0.42 + 0.58 * value).toFixed(2)}" />`);
  }
  return out.join("");
};

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  for (const card of cards) {
    await page.setContent(`<!doctype html>
      <html lang="${card.lang}"><meta charset="utf-8"><style>
      * { box-sizing: border-box; }
      body { margin: 0; width: 1200px; height: 630px; color: #f1f6ff; background: #0c1725;
        font-family: -apple-system, "PingFang SC", "Hiragino Sans GB", Arial, sans-serif; }
      .card { position: absolute; inset: 18px; border: 1px solid #344a64; border-radius: 24px; overflow: hidden;
        background: radial-gradient(115% 150% at 0 0, #1b314a 0, #111e30 67%, #0c1725 100%); }
      .left { position: absolute; left: 49px; top: 60px; width: 620px; }
      .brand { font-size: 17px; font-weight: 700; letter-spacing: .19em; color: #b7c7db; }
      .label { color: #8de9db; font-size: 19px; font-weight: 700; margin-top: 44px; letter-spacing: .12em; }
      h1 { font-size: 72px; line-height: 1.07; letter-spacing: -1.5px; margin: 14px 0 0; }
      p { font-size: 26px; line-height: 1.42; color: #c5d3e5; margin: 22px 0 0; }
      .stats { display: flex; gap: 28px; margin-top: 40px; }
      .stats > div { border-top: 2px solid #496179; padding-top: 10px; flex: 1; }
      strong { display: block; font-size: 32px; line-height: 1.15; white-space: nowrap; }
      small { color: #adc3da; display: block; font-size: 14px; font-weight: 700; letter-spacing: .05em; margin-top: 6px; }
      .map { position: absolute; left: 700px; top: 48px; width: 414px; height: 366px; display: block; }
      .levels { position: absolute; left: 700px; top: 434px; width: 414px; display: flex; gap: 10px; }
      .levels > div { flex: 1; background: #142840; border: 1px solid #4d6c8d; border-radius: 12px; padding: 13px 13px; height: 84px; }
      .levels b { display: block; font-size: 22px; }
      .levels span { display: block; font-size: 16px; color: #b7c7db; margin-top: 6px; white-space: nowrap; }
      </style>
      <body><main class="card">
      <section class="left">
        <div class="brand">SYSTEMCRAFTLAB</div>
        <div class="label">${card.label}</div>
        <h1>${card.title}</h1><p>${card.description}</p>
        <div class="stats">${card.stats.map(([value, name]) => `<div><strong>${value}</strong><small>${name}</small></div>`).join("")}</div>
      </section>
      <svg class="map" viewBox="0 0 414 366" aria-hidden="true">
        <defs><clipPath id="frame"><rect width="414" height="366" rx="16" /></clipPath></defs>
        <g clip-path="url(#frame)"><rect width="414" height="366" fill="#0f2033" />${hexagons()}</g>
        <rect x=".75" y=".75" width="412.5" height="364.5" rx="16" fill="none" stroke="#4d6c8d" stroke-width="1.5" />
      </svg>
      <div class="levels">${card.levels.map(([cell, bucket]) => `<div><b>${cell}</b><span>${bucket}</span></div>`).join("")}</div>
      </main></body></html>`);
    await page.evaluate(() => document.fonts.ready);
    const clipped = await page.evaluate(() => [...document.querySelectorAll("h1, p, strong, small, .levels span, .levels b")]
      .filter(node => node.scrollWidth > node.clientWidth + 1).map(node => node.textContent));
    if (clipped.length) throw new Error(`Clipped text: ${clipped.join(", ")}`);
    if (card.lang === "zh-CN") {
      const devtools = await page.context().newCDPSession(page);
      await devtools.send("DOM.enable");
      await devtools.send("CSS.enable");
      const { root } = await devtools.send("DOM.getDocument");
      const { nodeIds } = await devtools.send("DOM.querySelectorAll", { nodeId: root.nodeId, selector: "h1, p, .label, small, .levels span" });
      for (const nodeId of nodeIds) {
        const { fonts } = await devtools.send("CSS.getPlatformFontsForNode", { nodeId });
        if (fonts.some(font => /LastResort/i.test(font.familyName))) throw new Error(`Missing Chinese font: ${JSON.stringify(fonts)}`);
        const { node } = await devtools.send("DOM.describeNode", { nodeId, depth: -1 });
        if (/[\u3400-\u9fff]/.test(JSON.stringify(node)) && !fonts.some(font => /PingFang|Hiragino|Heiti/.test(font.familyName)))
          throw new Error(`Missing Chinese font: ${JSON.stringify(fonts)}`);
      }
    }
    await page.screenshot({ path: path.join(site, `public/social/heat-map${card.suffix}.png`) });
  }
} finally {
  await browser.close();
}
