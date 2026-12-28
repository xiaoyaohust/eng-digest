// Render the 1200x630 share cards for the Google Maps system design article.
// Run from site/:  node scripts/illustrations/google-maps/render-social.mjs
// The Chinese card needs a macOS Chinese font and fails if any glyph would fall back.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const cards = [{
  lang: "en", suffix: "", label: "SYSTEM DESIGN",
  title: "Google Maps<br>System Design",
  description: "Tiles on a CDN. The road graph in memory.<br>GPS points as live road speeds.",
  stats: [["1B", "DAILY USERS"], ["4.7 ms", "MLD QUERY, 4.19M NODES"], ["3 min", "TRAFFIC FRESHNESS"]],
  layers: ["Bandwidth", "Compute", "Writes"], parts: ["CDN tiles", "Road graph", "GPS stream"]
}, {
  lang: "zh-CN", suffix: ".zh-CN", label: "系统设计",
  title: "Google Maps<br>系统设计",
  description: "瓦片放 CDN，路网放内存，<br>GPS 点走流处理。",
  stats: [["10 亿", "日活用户"], ["4.7 ms", "419 万点 MLD 查询"], ["3 分钟", "路况新鲜度"]],
  layers: ["带宽", "计算", "写入"], parts: ["CDN 瓦片", "内存路网", "GPS 流"]
}];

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
      strong { display: block; font-size: 32px; line-height: 1.15; }
      small { color: #adc3da; display: block; font-size: 13px; font-weight: 700; letter-spacing: .05em; margin-top: 6px; }
      .map { position: absolute; left: 700px; top: 48px; width: 414px; height: 366px; display: block; }
      .legend { position: absolute; left: 700px; top: 434px; width: 414px; display: flex; gap: 12px; }
      .legend > div { flex: 1; background: #142840; border: 1px solid #4d6c8d; border-radius: 12px; padding: 13px 14px; height: 84px; }
      .legend b { display: block; font-size: 20px; }
      .legend span { display: block; font-size: 15px; color: #b7c7db; margin-top: 7px; white-space: nowrap; }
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
        <g clip-path="url(#frame)">
          <rect width="414" height="366" fill="#13263b" />
          <path d="M-10 300C70 262 96 316 170 292S300 318 424 262V376H-10Z" fill="#16405a" />
          <g fill="none" stroke="#33506f" stroke-width="7" stroke-linecap="round">
            <path d="M-10 92H424M-10 188H424M72 -10V270M190 -10V276M318 -10V280M190 92L318 188M72 188L190 92" />
          </g>
          <path d="M72 246V188L190 92H318V62" fill="none" stroke="#0c1725" stroke-width="20" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M72 246V188L131 140" fill="none" stroke="#72e4d6" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M131 140L190 92H236" fill="none" stroke="#ffc979" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M236 92H318V62" fill="none" stroke="#72e4d6" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" />
          <g stroke="#a0c6ff" stroke-opacity=".34" stroke-width="1.5" stroke-dasharray="4 6"><path d="M138 0V366M276 0V366M0 122H414M0 244H414" /></g>
          <circle cx="72" cy="246" r="13" fill="#f1f6ff" stroke="#2a6df0" stroke-width="7" />
          <path d="M318 48C304 30 296 22 296 8A22 22 0 0 1 340 8C340 22 332 30 318 48Z" transform="translate(0 20)" fill="#f9aaae" stroke="#0c1725" stroke-width="2" />
          <circle cx="318" cy="29" r="7" fill="#0c1725" />
          <g fill="#ffc979" stroke="#0c1725" stroke-width="1.5"><circle cx="150" cy="131" r="5" /><circle cx="168" cy="104" r="5" /><circle cx="196" cy="99" r="5" /><circle cx="218" cy="86" r="5" /></g>
        </g>
        <rect x=".75" y=".75" width="412.5" height="364.5" rx="16" fill="none" stroke="#4d6c8d" stroke-width="1.5" />
      </svg>
      <section class="legend">${card.layers.map((layer, i) => `<div><b style="color:${["#a0c6ff", "#72e4d6", "#ffc979"][i]}">${layer}</b><span>${card.parts[i]}</span></div>`).join("")}</section>
      </main></body></html>`);
    await page.evaluate(() => document.fonts.ready);
    const badLayout = await page.locator(".left, h1, p, small, strong, .legend > div, .legend span").evaluateAll(elements => elements.some(element =>
      element.scrollWidth > element.clientWidth + 1 || element.getBoundingClientRect().bottom > 595));
    if (badLayout) throw new Error("Social card text overflow: " + card.lang);
    if (card.lang === "zh-CN") {
      const devtools = await page.context().newCDPSession(page);
      await devtools.send("DOM.enable");
      await devtools.send("CSS.enable");
      const { root } = await devtools.send("DOM.getDocument");
      const { nodeIds } = await devtools.send("DOM.querySelectorAll", { nodeId: root.nodeId, selector: "h1, p, .label, small, .legend b" });
      for (const nodeId of nodeIds) {
        const { fonts } = await devtools.send("CSS.getPlatformFontsForNode", { nodeId });
        if (!fonts.some(font => /PingFang|Hiragino|Heiti/.test(font.familyName)) || fonts.some(font => /LastResort/i.test(font.familyName)))
          throw new Error(`Missing Chinese font: ${JSON.stringify(fonts)}`);
      }
    }
    await page.screenshot({ path: path.join(site, `public/social/google-maps${card.suffix}.png`) });
  }
} finally {
  await browser.close();
}
