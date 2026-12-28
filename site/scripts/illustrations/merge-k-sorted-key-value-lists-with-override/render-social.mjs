// Render the 1200x630 share cards for the k-way list merge guide.
// Run from site/:  node scripts/illustrations/merge-k-sorted-key-value-lists-with-override/render-social.mjs
// Writes public/social/merge-k-sorted-key-value-lists-with-override.png and the .zh-CN.png version.
// The Chinese card needs a font with Chinese glyphs (PingFang SC on macOS).
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");

const cards = {
  en: {
    file: "merge-k-sorted-key-value-lists-with-override.png",
    lang: "en",
    size: 70,
    title: "Merge K Sorted<br>Key-Value Lists<br>with Override",
    stat: "Min-heap, any k, O(N log k)",
    sub: "Coding interview guide in Java and Python",
    key: "key",
    result: "result",
    foot: "Same key, the later list wins",
  },
  zh: {
    file: "merge-k-sorted-key-value-lists-with-override.zh-CN.png",
    lang: "zh-CN",
    size: 76,
    title: "合并 K 个<br>有序键值链表<br>后者覆盖前者",
    stat: "小根堆，任意 k，O(N log k)",
    sub: "Coding 面试讲解，附 Java 和 Python 解法",
    key: "key",
    result: "结果",
    foot: "key 相同，后面的链表胜出",
  },
};

// The example from the article with one column per key. The lowest value in a column wins and drops to the result.
const lists = [["l0", "#8fb4ff", { 1: 70, 3: 20, 5: 30 }], ["l1", "#ffd166", { 2: 40, 3: 50 }], ["l2", "#5ce1cf", { 1: 15, 4: 80, 5: 90 }]];
const diagram = (c) => {
  const column = (key) => 84 + (key - 1) * 79, rowY = (i) => 44 + i * 74;
  const label = (y, text, color) => `<text class="fit" data-max="78" x="0" y="${y}" font-size="23" font-weight="800" fill="${color}">${text}</text>`;
  const cell = (x, y, value, color, fill, faded) => `<rect x="${x}" y="${y}" width="68" height="56" rx="11" fill="${fill}" stroke="${color}" stroke-width="2.5"${faded ? ' stroke-dasharray="6 5"' : ""}/>
      <text class="fit" data-max="60" x="${x + 34}" y="${y + 38}" text-anchor="middle" font-size="28" font-weight="800" fill="${faded ? "#8b9bb2" : "#ffffff"}">${value}</text>`;
  const parts = [label(26, c.key, "#a9b8cc"), label(338, c.result, "#ffffff")];
  for (const [i, [name, color]] of lists.entries()) parts.push(label(rowY(i) + 37, name, color));
  for (let key = 1; key <= 5; key++) {
    const x = column(key), winner = lists.findLastIndex(([, , pairs]) => key in pairs), color = lists[winner][1];
    parts.push(`<text x="${x + 34}" y="26" text-anchor="middle" font-size="24" font-weight="800" fill="#a9b8cc">${key}</text>`);
    lists.forEach(([, own, pairs], i) => {
      if (key in pairs) parts.push(cell(x, rowY(i), pairs[key], i === winner ? own : "#4a5b74", i === winner ? "#14253a" : "#101b2b", i !== winner));
    });
    parts.push(`<path d="M${x + 34} ${rowY(winner) + 60}V286" stroke="${color}" stroke-width="3.5"/><path d="M${x + 25} 284H${x + 43}L${x + 34} 297Z" fill="${color}"/>`);
    parts.push(cell(x, 301, lists[winner][2][key], color, "#1f5f63", false));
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
