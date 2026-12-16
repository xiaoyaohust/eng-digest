import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { readdir, readFile, mkdir, rename, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import sharp from "sharp";
import YAML from "yaml";
import { bodyFigures, mostLegible, pickCover, pickDiagrams } from "./lib/social-card-figure.mjs";
import { cardFingerprint, planCardWork } from "./lib/social-card-cache.mjs";
import { createFigureCards, diagramFrame, figureCardLayoutVersion, figureCardText } from "./lib/social-card-page.mjs";
import { wrapLocalizedText } from "./lib/social-card-text.mjs";

// Every published article gets a 1200x627 card per language. The card shows a
// figure from the article itself; only articles without any image or Mermaid
// diagram fall back to the text card drawn by cardSvg below.

const root = process.cwd();
const contentRoot = path.join(root, "src", "content");
const outputRoot = path.join(root, "public", "social", "auto");
const collections = ["system-design", "coding", "interviews", "field-notes", "science", "ai", "personal"];

const escapeXml = (value = "") => String(value).replace(/[<>&'\"]/g, (character) => ({
  "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;",
})[character]);

function wrap(text, limit) {
  const words = String(text).split(/\s+/);
  const lines = [];
  let line = "";
  for (const word of words) {
    if (`${line} ${word}`.trim().length > limit && line) {
      lines.push(line);
      line = word;
    } else line = `${line} ${word}`.trim();
  }
  if (line) lines.push(line);
  return lines;
}

async function walk(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = await Promise.all(entries.map((entry) => {
    const location = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(location) : location;
  }));
  return files.flat().filter((file) => /\.mdx?$/.test(file));
}

function frontmatter(source) {
  const match = source.match(/^---\s*\n([\s\S]*?)\n---/);
  return match ? YAML.parse(match[1]) : {};
}

// Bump when cardSvg's pixels change. Figure-card layout is versioned in social-card-page.mjs.
const textCardLayoutVersion = 1;

function cardSvg(data, collection, chinese = false) {
  const titleLines = chinese ? wrapLocalizedText(data.socialTitle ?? data.title, 36, 3) : wrap(data.socialTitle ?? data.title, 31).slice(0, 3);
  const descriptionLines = chinese ? wrapLocalizedText(data.socialDescription ?? data.description ?? "", 96, 2) : wrap(data.socialDescription ?? data.description ?? "", 72).slice(0, 2);
  const chineseLabel = { "system-design": "系统设计", coding: "编程面试", interviews: "面试经验", "field-notes": "工程札记", science: "计算与科学", ai: "人工智能基础", personal: data.category === "china-history" ? "中国通史" : "个人随笔" }[collection];
  const tags = chinese ? `中文版本 / ${chineseLabel}` : (data.tags ?? []).slice(0, 4).join("  /  ");
  const label = chinese ? chineseLabel : collection === "science" ? "COMPUTING FOR SCIENCE" : collection === "ai" ? "AI FOUNDATIONS" : collection === "personal" ? "PERSONAL INTEREST" : collection === "field-notes" ? "ENGINEERING" : collection.replace("-", " ").toUpperCase();
  const svg = `
    <svg width="1200" height="627" viewBox="0 0 1200 627" xmlns="http://www.w3.org/2000/svg">
      <rect width="1200" height="627" fill="#07111f"/>
      <defs><pattern id="grid" width="38" height="38" patternUnits="userSpaceOnUse"><path d="M38 0H0V38" fill="none" stroke="#17304a" stroke-width="1"/></pattern></defs>
      <rect width="1200" height="627" fill="url(#grid)" opacity=".55"/>
      <path d="M0 0H285" stroke="#21d4c2" stroke-width="7"/><path d="M285 0H350" stroke="#f4b942" stroke-width="7"/>
      <g transform="translate(76 68)">
        <rect x="0" y="0" width="44" height="44" fill="none" stroke="#4d708e" transform="rotate(45 22 22)"/>
        <circle cx="11" cy="31" r="3" fill="#21d4c2"/><circle cx="22" cy="22" r="3" fill="#21d4c2"/><circle cx="33" cy="13" r="3" fill="#f4b942"/>
        <text x="70" y="20" fill="#eef6ff" font-family="ui-monospace, monospace" font-size="18" font-weight="700" letter-spacing="2">ENG//KNOWLEDGE</text>
        <text x="70" y="42" fill="#7f96ad" font-family="ui-monospace, monospace" font-size="11" letter-spacing="3">${chinese ? "系统构筑实验室" : collection === "science" ? "RESEARCH / PUBLIC DATA" : collection === "ai" ? "CONCEPTS / EXPERIMENTS" : collection === "personal" ? "HISTORY / LANGUAGE / TRAVEL" : "INTERVIEW WORKBENCH"}</text>
      </g>
      <text x="76" y="178" fill="#21d4c2" font-family="ui-monospace, monospace" font-size="15" font-weight="700" letter-spacing="3">${escapeXml(label)} / ${chinese ? "文章" : collection === "science" ? "RESEARCH NOTE" : collection === "ai" ? "STUDY NOTE" : collection === "personal" ? "ESSAY" : "FIELD NOTE"}</text>
      ${titleLines.map((line, index) => `<text x="76" y="${252 + index * 67}" fill="#f5f8fc" font-family="Inter, Arial, sans-serif" font-size="${chinese ? 52 : 58}" font-weight="750" letter-spacing="${chinese ? 0 : -2}">${escapeXml(line)}</text>`).join("")}
      ${descriptionLines.map((line, index) => `<text x="76" y="${486 + index * 28}" fill="#9db0c3" font-family="Inter, Arial, sans-serif" font-size="20">${escapeXml(line)}</text>`).join("")}
      <line x1="76" y1="566" x2="1124" y2="566" stroke="#294158"/>
      <text x="76" y="599" fill="#f4b942" font-family="ui-monospace, monospace" font-size="13" font-weight="700" letter-spacing="2">${escapeXml(tags || "SYSTEMS / JUDGMENT / TRADE-OFFS")}</text>
      <text x="1124" y="599" text-anchor="end" fill="#7f96ad" font-family="ui-monospace, monospace" font-size="13">SYSTEMCRAFTLAB.COM</text>
    </svg>`;
  return chinese ? svg.replaceAll(/font-family="[^"]+"/g, 'font-family="Noto Sans SC"') : svg;
}

const manifestPath = path.join(root, ".cache", "social-cards.json");
const force = process.env.SOCIAL_CARDS_FORCE === "1";

function packageVersion(name) {
  return JSON.parse(readFileSync(new URL(`../node_modules/${name}/package.json`, import.meta.url), "utf8")).version;
}

async function hashFile(file) {
  return createHash("sha256").update(await readFile(file)).digest("hex");
}

async function publicFileHash(src) {
  const pathname = path.posix.normalize(decodeURIComponent(new URL(src, "http://cards.invalid").pathname));
  return hashFile(path.join(root, "public", pathname));
}

async function layoutFingerprint() {
  const hash = createHash("sha256");
  hash.update(String(textCardLayoutVersion));
  hash.update(String(figureCardLayoutVersion));
  hash.update(packageVersion("mermaid"));
  hash.update(packageVersion("mermaid-isomorphic"));
  hash.update(packageVersion("playwright"));
  hash.update(packageVersion("sharp"));
  hash.update(packageVersion("@fontsource-variable/noto-serif-sc"));
  hash.update(JSON.stringify([process.platform, process.arch, process.versions.icu]));
  for (const file of [
    new URL(import.meta.url),
    new URL("./lib/social-card-page.mjs", import.meta.url),
    new URL("./lib/social-card-text.mjs", import.meta.url),
    new URL("./lib/social-card-figure.mjs", import.meta.url),
    new URL("../src/data/personal.ts", import.meta.url),
    new URL("../src/lib/mermaidCache.mjs", import.meta.url),
    new URL("../src/lib/socialCover.ts", import.meta.url),
    new URL("./fonts/NotoSansSC-Regular.ttf", import.meta.url),
    new URL("./fonts/fonts.conf", import.meta.url),
  ]) hash.update(await readFile(file));
  return hash.digest("hex");
}

async function listPngs(directory, prefix = "") {
  let entries;
  try {
    entries = await readdir(directory, { withFileTypes: true });
  } catch (error) {
    if (error.code === "ENOENT") return [];
    throw error;
  }
  const files = await Promise.all(entries.map(async (entry) => {
    const relative = prefix ? `${prefix}/${entry.name}` : entry.name;
    return entry.isDirectory() ? listPngs(path.join(directory, entry.name), relative) : (entry.name.endsWith(".png") ? [relative] : []);
  }));
  return files.flat();
}

const layout = await layoutFingerprint();
const cards = [];
const writeCard = async (data, collection, destination, chinese = false) => {
  await mkdir(path.dirname(destination), { recursive: true });
  await sharp(Buffer.from(cardSvg(data, collection, chinese))).png({ quality: 92 }).toFile(destination);
};
for (const collection of collections) {
  const sourceDirectory = path.join(contentRoot, collection);
  for (const file of await walk(sourceDirectory)) {
    const source = await readFile(file, "utf8");
    const data = frontmatter(source);
    if (!data.title || data.draft) continue;
    const original = bodyFigures(source);
    const queue = async (cardData, cardDestination, chinese, translated) => {
      const cover = pickCover(original, data.socialCover, translated);
      const { diagrams, localizedDiagrams } = cover ? { diagrams: [], localizedDiagrams: [] } : pickDiagrams(original, translated);
      const relative = path.relative(outputRoot, cardDestination);
      const text = figureCardText({ data: cardData, collection, chinese });
      const payload = {
        layout,
        collection,
        chinese,
        text,
        description: cardData.socialDescription ?? cardData.description ?? "",
        tags: cardData.tags ?? [],
        category: cardData.category ?? "",
      };
      if (cover || diagrams.length) {
        cards.push({
          kind: "figure",
          data: cardData,
          collection,
          destination: cardDestination,
          relative,
          chinese,
          cover,
          diagrams,
          localizedDiagrams,
          fingerprint: cardFingerprint({
            ...payload,
            cover: cover && { ...cover, bytes: await publicFileHash(cover.src) },
            diagrams,
            localizedDiagrams,
          }),
        });
      } else {
        cards.push({
          kind: "text",
          data: cardData,
          collection,
          destination: cardDestination,
          relative,
          chinese,
          fingerprint: cardFingerprint(payload),
        });
      }
    };
    const relative = path.relative(sourceDirectory, file).replace(/\.mdx?$/, "");
    const destination = path.join(outputRoot, collection, `${relative}.png`);
    // Articles with bespoke socialImage do not use an auto-generated primary card,
    // though a translated version still renders its localized auto card below.
    if (!data.socialImage) await queue(data, destination, data.lang === "zh-CN");
    const translatedFile = path.join(contentRoot, "translations", collection, `${relative}.md`);
    let translatedSource;
    try { translatedSource = await readFile(translatedFile, "utf8"); }
    catch (error) {
      if (error.code !== "ENOENT") throw error;
      try { translatedSource = await readFile(translatedFile.replace(/\.md$/, ".mdx"), "utf8"); }
      catch (error) { if (error.code === "ENOENT") continue; throw error; }
    }
    const translated = frontmatter(translatedSource);
    const translatedLang = translated.lang ?? "zh-CN";
    if (translated.draft || translatedLang === (data.lang ?? "en")) continue;
    const translatedData = { category: data.category, ...translated };
    const translatedDestination = path.join(outputRoot, collection, `${relative}.${translatedLang}.png`);
    await queue(translatedData, translatedDestination, translatedLang === "zh-CN", bodyFigures(translatedSource));
  }
}
let manifest = {};
if (!force) {
  try { manifest = JSON.parse(await readFile(manifestPath, "utf8")); }
  catch (error) {
    if (error.code !== "ENOENT" && !(error instanceof SyntaxError)) throw error;
  }
  if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) manifest = {};
}
const existing = new Set(await listPngs(outputRoot));
const { stale, fresh, orphans, nextManifest } = planCardWork(cards, force ? {} : manifest, existing);
await Promise.all(orphans.map((relative) => rm(path.join(outputRoot, relative), { force: true })));

const staleText = stale.filter((card) => card.kind === "text" && !card.chinese);
const staleChineseText = stale.filter((card) => card.kind === "text" && card.chinese);
const staleFigures = stale.filter((card) => card.kind === "figure");
for (const card of staleText) await writeCard(card.data, card.collection, card.destination, card.chinese);
if (staleFigures.length) {
  // Runs before FONTCONFIG_FILE is narrowed to the bundled font below: Chromium
  // would inherit it and lose the system fonts that figures rely on.
  // Choose each article's diagram by legibility, from the original so that both
  // languages show the same one, then draw the localized version.
  const { render, renderDiagrams, close } = await createFigureCards(root);
  try {
    const sources = [...new Set(staleFigures.flatMap((card) => [...card.diagrams, ...card.localizedDiagrams]))];
    const rendered = new Map((await renderDiagrams(sources)).map((diagram, index) => [sources[index], diagram]));
    await Promise.all(staleFigures.map(async ({ diagrams, localizedDiagrams, ...card }) => {
      const index = diagrams.length ? mostLegible(diagrams.map((diagram) => rendered.get(diagram)), diagramFrame) : 0;
      await mkdir(path.dirname(card.destination), { recursive: true });
      await render({ ...card, diagram: rendered.get(localizedDiagrams[index]) });
    }));
  } finally {
    await close();
  }
}
if (staleChineseText.length) {
  // Register the bundled font with the same font engine used by SVG rendering.
  // This runs after English artwork, preserving the existing English cards.
  process.env.FONTCONFIG_FILE ??= path.join(root, "scripts/fonts/fonts.conf");
  await sharp({ text: { text: "中文", font: "Noto Sans SC 12", fontfile: path.join(root, "scripts/fonts/NotoSansSC-Regular.ttf"), rgba: true } }).png().toBuffer();
  for (const card of staleChineseText) await writeCard(card.data, card.collection, card.destination, true);
}
await mkdir(path.dirname(manifestPath), { recursive: true });
const temporaryManifest = `${manifestPath}.${process.pid}.tmp`;
await writeFile(temporaryManifest, JSON.stringify(nextManifest));
await rename(temporaryManifest, manifestPath);
console.log(`Generated ${stale.length} social preview cards, skipped ${fresh.length} unchanged.`);
