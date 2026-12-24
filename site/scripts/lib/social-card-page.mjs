// Draws share cards that pair a figure from the article with its title.
//
// The figure takes the left 760 of 1200 pixels, so it also fills most of the
// centered square that chat apps such as WeChat cut out for their thumbnails.
// Cards are laid out in headless Chromium, the browser the build already needs
// for Mermaid, so SVG figures look the same here as they do in the article.
import { readFile } from "node:fs/promises";
import path from "node:path";
import { createMermaidRenderer } from "mermaid-isomorphic";
import { chromium } from "playwright";
import sharp from "sharp";
import { personalCategories } from "../../src/data/personal.ts";
import {
  createDiagramCache,
  defaultMermaidCacheDir,
  defaultMermaidFontFamily,
  diagramCacheKey,
  mermaidRuntimeVersions,
  readDiagramCache,
  rewritePrefix,
  stablePrefix,
  writeDiagramCache,
} from "../../src/lib/mermaidCache.mjs";

export const figureCardLayoutVersion = 2;
const diagramInset = 34;
/** Room for a Mermaid diagram inside the 760x627 figure. */
export const diagramFrame = { width: 760 - diagramInset * 2, height: 627 - diagramInset * 2 };
const figureFrame = { width: 760, height: 627 };
const origin = "http://cards.invalid";
const workers = 4;

const escapeHtml = (value = "") => String(value).replace(/[<>&"]/g, (character) => ({
  "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;",
})[character]);

/** Chinese has no spaces, so mark word starts as the only places to break.
    Single characters such as 的 stay with the word before them. */
const chineseWords = (text) => [...new Intl.Segmenter("zh-CN", { granularity: "word" }).segment(text)]
  .map(({ segment, isWordLike }) => `${isWordLike && segment.length > 1 ? "<wbr>" : ""}${escapeHtml(segment)}`).join("");

const sections = {
  "system-design": ["System Design", "系统设计"],
  coding: ["Coding Patterns", "编程面试"],
  interviews: ["Interview Experiences", "面试经验"],
  "field-notes": ["Engineering Field Notes", "工程札记"],
  science: ["Computing for Science", "计算与科学"],
  ai: ["AI Foundations", "人工智能基础"],
};

const css = `
  @import url("/serif/index.css");
  @font-face { font-family: "Card Sans SC"; src: url("/sans-sc.ttf"); }
  * { box-sizing: border-box; margin: 0; }
  body { display: flex; width: 1200px; height: 627px; overflow: hidden; }
  .figure { position: relative; flex: none; width: 760px; height: 627px; overflow: hidden; }
  .figure .window { position: absolute; overflow: hidden; }
  .figure img { position: absolute; max-width: none; }
  .figure svg { position: absolute; inset: ${diagramInset}px; width: ${diagramFrame.width}px !important; height: ${diagramFrame.height}px !important; max-width: none !important; }
  .text { position: relative; display: flex; flex: 1; flex-direction: column; min-width: 0; padding: 48px 40px 42px 42px; }
  h1 { flex: 1; min-height: 0; overflow: hidden; font-size: 50px; line-height: 1.2; }
  .chinese h1 { line-height: 1.36; word-break: keep-all; }
  .foot { display: flex; align-items: center; justify-content: space-between; }

  .heritage .text { border-left: 6px double #b3a68d; background: repeating-linear-gradient(90deg, rgba(120, 88, 52, .12) 0 1px, transparent 1px 40px), #f8f4ea; color: #25211b; font-family: "Noto Serif SC Variable", serif; }
  .heritage .kicker { margin-bottom: 24px; color: #a5382b; font-size: 22px; font-weight: 600; }
  .heritage h1 { font-weight: 700; }
  .heritage .site { color: #665d4f; font-size: 18px; }
  .seal { display: grid; width: 66px; height: 66px; border: 3px solid #a5382b; border-radius: 5px; background: #a5382b; box-shadow: inset 0 0 0 2px #f8f0e0; color: #f8f0e0; font-size: 42px; font-weight: 700; line-height: 1; place-items: center; }

  .workbench .text { border-top: 7px solid #21d4c2; background: linear-gradient(#17304a 1px, transparent 1px) 0 0 / 38px 38px, linear-gradient(90deg, #17304a 1px, transparent 1px) 0 0 / 38px 38px, #07111f; color: #f5f8fc; font-family: Inter, Arial, "Liberation Sans", "Card Sans SC", sans-serif; }
  .workbench .kicker { margin-bottom: 24px; color: #21d4c2; font-size: 21px; font-weight: 700; }
  .workbench h1 { font-weight: 750; letter-spacing: -.02em; }
  /* Lead with the bundled font: as a later fallback it can lose to the empty boxes of a Latin system font. */
  .workbench.chinese .text { font-family: "Card Sans SC", sans-serif; }
  .workbench.chinese h1 { letter-spacing: 0; }
  .workbench .site { color: #9db0c3; font: 17px ui-monospace, "Liberation Mono", monospace; }
  .workbench .brand { color: #f4b942; font: 700 17px ui-monospace, "Liberation Mono", monospace; }
`;

const cjkRange = "U+2E80-303F, U+31C0-31EF, U+3400-4DBF, U+4E00-9FFF, U+F900-FAFF, U+FE30-FE4F, U+FF00-FFEF";
const hasCjk = /[\u2e80-\u303f\u31c0-\u31ef\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef]/;

/**
 * An SVG shown through <img> cannot use the card's web fonts, so live Chinese
 * labels depended on the build machine's fallback and could become empty boxes.
 * Carry the bundled font inside the SVG, for CJK characters only: Latin text and
 * math keep the figure's own fonts and widths.
 */
export function embedCjkFont(svg, fontBase64) {
  if (!/<text\b/.test(svg) || !hasCjk.test(svg)) return svg;
  const face = `<style>@font-face { font-family: "Card CJK"; src: url("data:font/ttf;base64,${fontBase64}"); unicode-range: ${cjkRange}; }</style>`;
  return svg
    .replace(/(\bfont-family\s*=\s*)(["'])/g, (_, name, quote) => `${name}${quote}${quote === '"' ? "'Card CJK'" : '"Card CJK"'}, `)
    // An unquoted family name is valid here whichever quotes a style attribute uses.
    .replace(/(\bfont-family\s*:\s*)/g, "$1Card CJK, ")
    .replace(/<svg\b[^>]*>/, (open) => `${open}${face}`);
}

/** Background that continues the figure's own edge, so letterboxing is invisible. */
async function edgeColor(file, [left, top]) {
  const image = sharp(file);
  const { width, height } = await image.metadata();
  const { data } = await image.flatten({ background: "#ffffff" }).extract({
    left: Math.min(width - 1, Math.round(left * width) + 12), top: Math.min(height - 1, Math.round(top * height) + 12), width: 1, height: 1,
  }).raw().toBuffer({ resolveWithObject: true });
  return `rgb(${data[0]}, ${data[1]}, ${data[2]})`;
}

async function imageFigure(root, { src, crop, fit }) {
  // Use the same path for Sharp and the browser, including escaped filenames.
  const pathname = path.posix.normalize(decodeURIComponent(new URL(src, origin).pathname));
  const file = path.join(root, "public", pathname);
  const url = pathname.split("/").map(encodeURIComponent).join("/");
  const { width, height } = await sharp(file).metadata();
  const [left, top, cropWidth, cropHeight] = crop;
  const area = { width: width * cropWidth, height: height * cropHeight };
  const padding = fit === "contain" ? 22 : 0;
  const ratios = [(figureFrame.width - padding * 2) / area.width, (figureFrame.height - padding * 2) / area.height];
  const scale = fit === "contain" ? Math.min(...ratios) : Math.max(...ratios);
  const box = { width: area.width * scale, height: area.height * scale };
  return {
    background: await edgeColor(file, crop),
    html: `<div class="window" style="left:${(figureFrame.width - box.width) / 2}px;top:${(figureFrame.height - box.height) / 2}px;width:${box.width}px;height:${box.height}px">
      <img src="${origin}/public${url}" style="width:${width * scale}px;height:${height * scale}px;left:${-left * width * scale}px;top:${-top * height * scale}px"></div>`,
  };
}

export function figureCardText({ data, collection, chinese }) {
  const heading = data.socialTitle ?? data.title;
  if (collection === "personal") {
    const category = personalCategories[data.category];
    return { heading, kicker: chinese ? category.chineseName : category.name, seal: category.seal };
  }
  return { heading, kicker: sections[collection][chinese ? 1 : 0] };
}

function textColumn(card) {
  const { heading, kicker, seal } = figureCardText(card);
  const title = card.chinese ? chineseWords(heading) : escapeHtml(heading);
  if (seal) {
    return `<p class="kicker">${escapeHtml(kicker)}</p><h1>${title}</h1><div class="foot"><span class="site">systemcraftlab.com</span><span class="seal">${seal}</span></div>`;
  }
  return `<p class="kicker">${escapeHtml(kicker)}</p><h1>${title}</h1><div class="foot"><span class="brand">ENG//KNOWLEDGE</span><span class="site">systemcraftlab.com</span></div>`;
}

export async function createFigureCards(root) {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1200, height: 627 } });
  // Serve local files to the cards and nothing else; the build stays offline.
  const serif = path.join(root, "node_modules/@fontsource-variable/noto-serif-sc");
  const sansPath = path.join(root, "scripts/fonts/NotoSansSC-Regular.ttf");
  const sansBase64 = (await readFile(sansPath)).toString("base64");
  await context.route("**/*", async (route) => {
    const { origin: from, pathname } = new URL(route.request().url());
    const name = decodeURIComponent(pathname);
    if (from !== origin) return route.abort();
    if (name === "/") return route.fulfill({ contentType: "text/html", body: "" });
    const file = name === "/sans-sc.ttf" ? sansPath
      : name.startsWith("/serif/") ? path.join(serif, name.slice(7))
      : path.join(root, name);
    if (name.startsWith("/public/") && /\.svg$/i.test(name)) {
      return route.fulfill({ contentType: "image/svg+xml", body: embedCjkFont(await readFile(file, "utf8"), sansBase64) });
    }
    return route.fulfill({ path: file });
  });
  const idle = await Promise.all(Array.from({ length: workers }, async () => {
    const page = await context.newPage();
    await page.goto(`${origin}/`);
    return page;
  }));
  const waiting = [];
  const acquire = () => idle.pop() ?? new Promise((resolve) => waiting.push(resolve));
  const release = (page) => { const next = waiting.shift(); if (next) next(page); else idle.push(page); };

  let mermaidRenderer;
  const diagramCache = createDiagramCache({
    readCache: (key) => readDiagramCache(defaultMermaidCacheDir, key),
    writeCache: (key, value) => writeDiagramCache(defaultMermaidCacheDir, key, value),
  });
  const { mermaidVersion, playwrightVersion, platform } = mermaidRuntimeVersions();

  return {
    async renderDiagrams(sources) {
      if (sources.length === 0) return [];
      mermaidRenderer ??= createMermaidRenderer();
      const rendered = await diagramCache.render({
        sources,
        themeName: "light",
        mermaidTheme: "default",
        fontFamily: defaultMermaidFontFamily,
        mermaidVersion,
        playwrightVersion,
        platform,
        renderBatch: (batch, prefix) => mermaidRenderer(batch, {
          prefix,
          mermaidConfig: { theme: "default", fontFamily: defaultMermaidFontFamily },
        }),
      });
      return rendered.map((value, index) => {
        const key = diagramCacheKey({
          source: sources[index],
          themeName: "light",
          mermaidTheme: "default",
          fontFamily: defaultMermaidFontFamily,
          mermaidVersion,
          playwrightVersion,
          platform,
        });
        return {
          ...value,
          svg: rewritePrefix(value.svg, stablePrefix(key), "card-0"),
        };
      });
    },

    async render({ cover, diagram, destination, ...card }) {
      const figure = cover ? await imageFigure(root, cover) : { background: "#ffffff", html: diagram.svg };
      const classes = [card.collection === "personal" ? "heritage" : "workbench", card.chinese && "chinese"].filter(Boolean).join(" ");
      const page = await acquire();
      try {
        await page.setContent(`<!doctype html><html lang="${card.chinese ? "zh-CN" : "en"}"><head><base href="${origin}/"><style>${css}</style></head>
          <body class="${classes}"><div class="figure" style="background:${figure.background}">${figure.html}</div><div class="text">${textColumn(card)}</div></body></html>`);
        const problem = await page.evaluate(async () => {
          await document.fonts.ready;
          for (const image of document.images) {
            try { await image.decode(); } catch { return `cannot load ${image.src}`; }
          }
          // Long titles step down until they fit their column.
          const title = document.querySelector("h1");
          for (let size = 50; size > 22 && (title.scrollHeight > title.clientHeight || title.scrollWidth > title.clientWidth); size -= 2) {
            title.style.fontSize = `${size - 2}px`;
          }
          return undefined;
        });
        if (problem) throw new Error(`${destination}: ${problem}`);
        const screenshot = await page.screenshot();
        // Photographs make heavy PNGs; a palette keeps previews quick to fetch.
        await sharp(screenshot).png({ palette: true, quality: 90 }).toFile(destination);
      } finally {
        release(page);
      }
    },

    close: () => browser.close(),
  };
}
