// Render the 1200x630 share cards for the LLM inference serving article.
// Run from site/:  node scripts/illustrations/online-llm-inference-serving/render-social.mjs
// The Chinese card needs a macOS Chinese font and fails if any glyph would fall back.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const cards = [{
  lang: "en", suffix: "", label: "SYSTEM DESIGN",
  title: "LLM Inference<br>Serving",
  description: "Admit by tokens. Batch inside the replica.<br>Fence every slot before reuse.",
  stats: [["100K", "REQUESTS PER SECOND"], ["15M/s", "GENERATED TOKENS"], ["13,000", "GPU GROUPS TO PLAN"]],
  flow: ["Inference Gateway", "Model-Aware Router", "GPU Serving Replica"], batch: "CONTINUOUS BATCHING",
  legend: [["Prefill", "Compute"], ["Decode", "Bandwidth"], ["KV cache", "Memory"]]
}, {
  lang: "zh-CN", suffix: ".zh-CN", label: "系统设计",
  title: "LLM Inference<br>Serving 系统",
  description: "按 token 准入，在副本内组批，<br>slot 复用前先等 GPU 完成。",
  stats: [["10 万", "峰值每秒请求数"], ["1,500 万", "每秒生成 token"], ["13,000", "规划 GPU 组数"]],
  flow: ["Inference Gateway", "Model-Aware Router", "GPU 推理副本"], batch: "连续批处理",
  legend: [["Prefill", "瓶颈在算力"], ["Decode", "瓶颈在带宽"], ["KV cache", "瓶颈在显存"]]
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
        <rect x=".75" y=".75" width="412.5" height="364.5" rx="16" fill="#13263b" stroke="#4d6c8d" stroke-width="1.5" />
        ${card.flow.map((name, i) => `<rect x="24" y="${20 + i * 62}" width="300" height="42" rx="9" fill="#0c1725" stroke="${["#a0c6ff", "#a0c6ff", "#72e4d6"][i]}" stroke-width="1.5" /><text x="42" y="${47 + i * 62}" font-size="18" font-weight="700" fill="#f1f6ff">${name}</text>${i < 2 ? `<path d="M174 ${63 + i * 62}v13m-6 -6l6 7l6 -7" fill="none" stroke="#a0c6ff" stroke-width="2.5" />` : ""}`).join("")}
        <path d="M324 165H374V41H332m8 -7l-9 7l9 7" fill="none" stroke="#72e4d6" stroke-width="3" />
        <text x="24" y="216" font-size="14" font-weight="700" letter-spacing="1" fill="#adc3da">${card.batch}</text>
        ${[[[12, "#72e4d6"]], [[4, "#72e4d6"], [8, "#a0c6ff"]], [[6, "#72e4d6"], [6, "#a0c6ff"]], [[3, "#72e4d6"], [1.5, "#ffc979"], [1.5, "#ffc979"], [1.5, "#ffc979"], [4.5, "#a0c6ff"]]].map((row, r) => { let x = 24; return row.map(([n, color]) => { const w = n * 30.5; const out = `<rect x="${x}" y="${228 + r * 31}" width="${w - 3}" height="25" rx="4" fill="${color}" />`; x += w; return out; }).join(""); }).join("")}
      </svg>
      <section class="legend">${card.legend.map(([name, limit], i) => `<div><b style="color:${["#ffc979", "#72e4d6", "#a0c6ff"][i]}">${name}</b><span>${limit}</span></div>`).join("")}</section>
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
      const { nodeIds } = await devtools.send("DOM.querySelectorAll", { nodeId: root.nodeId, selector: "h1, p, .label, small, .legend span" });
      for (const nodeId of nodeIds) {
        const { fonts } = await devtools.send("CSS.getPlatformFontsForNode", { nodeId });
        if (!fonts.some(font => /PingFang|Hiragino|Heiti/.test(font.familyName)) || fonts.some(font => /LastResort/i.test(font.familyName)))
          throw new Error(`Missing Chinese font: ${JSON.stringify(fonts)}`);
      }
    }
    await page.screenshot({ path: path.join(site, `public/social/online-llm-inference-serving${card.suffix}.png`) });
  }
} finally {
  await browser.close();
}
