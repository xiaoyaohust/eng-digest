// Render the 1200x630 share cards for the Flight Entertainment System article.
// Run from site/:  node scripts/illustrations/flight-entertainment-system/render-social.mjs
// The Chinese card needs a macOS Chinese font and fails if any glyph would fall back.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = [{
  lang: "en", suffix: "", label: "SYSTEM DESIGN",
  title: "Flight Entertainment<br>System Design",
  description: "Signed ground releases.<br>Offline playback for a full cabin.",
  ground: "Ground release", signing: "SIGNED", cabin: "Private aircraft LAN",
  replica: "Media replicas", audience: "SEATS", deadline: "GROUND UPDATE"
}, {
  lang: "zh-CN", suffix: ".zh-CN", label: "系统设计",
  title: "机上娱乐系统设计",
  description: "地面签名发布。<br>满舱乘客可离线播放。",
  ground: "地面内容发布", signing: "签名", cabin: "机上私有网络",
  replica: "双媒体副本", audience: "座椅终端", deadline: "地面更新"
}];
const rows = Array.from({ length: 4 }, (_, row) => [...Array(6)].map((_, col) => {
  const x = 67 + col * 37 + (col >= 3 ? 20 : 0), y = 116 + row * 35;
  return `<path d="M${x} ${y + 7}v-7q0 -5 5 -5h9q5 0 5 5v7m-19 0v6q0 5 5 5h9q5 0 5 -5v-6z" />`;
}).join("")).join("");

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  for (const card of cards) {
    await page.setContent(`<!doctype html>
      <html lang="${card.lang}"><meta charset="utf-8"><style>
      * { box-sizing: border-box; }
      body { margin: 0; width: 1200px; height: 630px; color: #f1f6ff; background: #0c1725;
        font-family: -apple-system, "PingFang SC", "Hiragino Sans GB", Arial, sans-serif; }
      .card { position: absolute; inset: 18px; border: 1px solid #344a64; border-radius: 24px;
        background: radial-gradient(115% 150% at 0 0, #1b314a 0, #111e30 67%, #0c1725 100%); overflow: hidden; }
      .left { position: absolute; left: 49px; top: 92px; width: 625px; }
      .brand { font-size: 17px; font-weight: 700; letter-spacing: .19em; color: #b7c7db; }
      .label { color: #8de9db; font-size: 19px; font-weight: 700; margin-top: 40px; letter-spacing: .12em; }
      h1 { font-size: ${card.lang === "en" ? 58 : 65}px; line-height: 1.07; letter-spacing: -1.2px; margin: 13px 0 0; }
      p { font-size: 25px; line-height: 1.4; color: #c5d3e5; margin: 20px 0 0; }
      .stats { display: flex; gap: 40px; margin-top: 39px; }
      .stats > div { border-top: 2px solid #496179; min-width: 140px; padding-top: 9px; }
      strong { display: block; font-size: 32px; line-height: 1.1; font-weight: 700; }
      small { color: #adc3da; display: block; font-size: 13px; font-weight: 700; letter-spacing: .08em; margin-top: 7px; }
      .right { position: absolute; left: 720px; top: 78px; width: 390px; }
      .release { border: 1px solid #765e43; background: #2e2930; border-radius: 12px; display: flex;
        height: 59px; align-items: center; justify-content: space-between; padding: 0 17px; font-size: 22px; font-weight: 700; }
      .release span { color: #ffd08c; font-size: 14px; letter-spacing: .09em; }
      .arrow { border-left: 2px dashed #ffca80; height: 34px; margin: 0 0 3px 195px; position: relative; }
      .arrow::after { content: ""; width: 8px; height: 8px; border-bottom: 2px solid #ffca80; border-right: 2px solid #ffca80;
        position: absolute; bottom: 0; left: -6px; transform: rotate(45deg); }
      .plane { background: #142840; border: 1px solid #4d6c8d; border-radius: 16px; padding: 16px 15px 20px; }
      .plane > b { display: block; text-align: center; font-size: 22px; }
      svg { width: 100%; height: 250px; display: block; }
      .caption { text-align: center; font-size: 16px; color: #a9bed6; }
      </style>
      <body><main class="card">
      <section class="left">
        <div class="brand">SYSTEMCRAFTLAB</div>
        <div class="label">${card.label}</div>
        <h1>${card.title}</h1><p>${card.description}</p>
        <div class="stats"><div><strong>300</strong><small>${card.audience}</small></div>
        <div><strong>30 min</strong><small>${card.deadline}</small></div></div>
      </section>
      <section class="right">
        <div class="release">${card.ground}<span>${card.signing}</span></div>
        <div class="arrow"></div>
        <div class="plane"><b>${card.cabin}</b>
          <svg viewBox="0 0 358 280" aria-hidden="true">
            <path d="M54 93Q54 67 84 67H274Q304 67 304 93V255H54Z" fill="#0f2034" stroke="#355572" stroke-width="1.5" />
            <path d="M117 39v40l62 17 62-17V39M179 96v156" fill="none" stroke="#7fe8d8" stroke-width="2.5" stroke-linecap="round" />
            <g fill="#174047" stroke="#7fe8d8" stroke-width="1.5">
              <rect x="82" y="15" width="70" height="32" rx="8" />
              <rect x="206" y="15" width="70" height="32" rx="8" />
            </g>
            <g text-anchor="middle" fill="#defbf5" font-family="Arial,sans-serif" font-size="21" font-weight="700">
              <text x="117" y="38">A</text><text x="241" y="38">B</text>
            </g>
            <g fill="#1e3c58" stroke="#86aacd" stroke-width="1.4">${rows}</g>
          </svg>
          <div class="caption">${card.replica}</div>
        </div>
      </section>
      </main></body></html>`);
    await page.evaluate(() => document.fonts.ready);
    const badLayout = await page.locator(".left,.right,h1,p").evaluateAll(elements => elements.some(element =>
      element.scrollWidth > element.clientWidth + 1 || element.getBoundingClientRect().bottom > 595));
    if (badLayout) throw new Error("Social card text overflow: " + card.lang);
    if (card.lang === "zh-CN") {
      const devtools = await page.context().newCDPSession(page);
      await devtools.send("DOM.enable");
      await devtools.send("CSS.enable");
      const { root } = await devtools.send("DOM.getDocument");
      const { nodeIds } = await devtools.send("DOM.querySelectorAll", { nodeId: root.nodeId, selector: "h1, p, .label, .release, .plane > b, .caption, small" });
      for (const nodeId of nodeIds) {
        const { fonts } = await devtools.send("CSS.getPlatformFontsForNode", { nodeId });
        if (!fonts.some(font => /PingFang|Hiragino|Heiti/.test(font.familyName)) || fonts.some(font => /LastResort/i.test(font.familyName)))
          throw new Error(`Missing Chinese font: ${JSON.stringify(fonts)}`);
      }
    }
    await page.screenshot({ path: path.join(site, `public/social/flight-entertainment-system${card.suffix}.png`) });
  }
} finally {
  await browser.close();
}
