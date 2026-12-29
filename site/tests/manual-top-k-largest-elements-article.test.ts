import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parse } from "yaml";

const slug = "manual-top-k-largest-elements";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);

const fences = /```(java|python|text)\n([\s\S]*?)```/g;
const blocks = (text: string) => [...text.matchAll(fences)].map(([, language, code]) => [language, code]);
const outline = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "")
  .replace(fences, (_, language) => `CODE ${language}`)
  .trim().split(/\n\s*\n/).map(block => {
    if (block.startsWith("#")) return block.split(" ")[0];
    if (block.startsWith("CODE ")) return block;
    if (block.startsWith("<figure")) return "figure";
    if (/^(?:\||- |\d+\. )/.test(block)) return block.split("\n").length;
    return "paragraph";
  });

test("Top K translations share an outline and unchanged runnable code", () => {
  assert.deepEqual(outline(zh), outline(en));
  assert.deepEqual(blocks(zh), blocks(en));
  assert.deepEqual(blocks(en).map(([language]) => language), ["java", "python", "text"]);
  const [[, java], [, python], [, output]] = blocks(en);
  for (const code of [java, python, output]) assert.match(code, /^[\x00-\x7f]*$/);
  assert.doesNotMatch(java, /\bPriorityQueue\b|\b(?:Arrays|Collections)\.sort\s*\(|\.sorted\s*\(/);
  assert.doesNotMatch(python, /\bheapq\b|\bsorted\s*\(|\.sort\s*\(/);
  assert.equal(output.trimEnd().split("\n").length, 12);
  assert.match(output, /^Heap order: \[7, 9, 8\]\nDescending: \[9, 8, 7\]\nOriginal: \[4, 1, 7, 2, 9, 3, 8\]\n$/m);
});

test("Top K titles and prose follow Coding conventions, with outlined figures and localized cards", () => {
  const bannedEn = /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|bottom line|key takeaway|in short)\b|at the end of the day|Conclusion:|it['’]s worth noting|what['’]s important is|isn['’]t about/i;
  const bannedZh = /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/;
  for (const [lang, text, banned] of [["en", en, bannedEn], ["zh", zh, bannedZh]] as const) {
    const [, yaml] = text.split(/^---$/m);
    const meta = parse(yaml);
    assert.equal(meta.draft, false);
    assert.doesNotMatch(meta.title, /chapter|section|part\s*\d|第.+[章节篇]|^\s*\d/i);
    const prose = text.replace(fences, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
      .replace(/^\|[ |:-]+\|$/gm, "").replace(/^\s*---\s*$/gm, "").replace(/^- /gm, "");
    assert.doesNotMatch(prose, /[—–‑]|--| - |\$/);
    assert.doesNotMatch(prose, banned);
    assert.equal(meta.socialImage.src, `/social/${slug}${lang === "zh" ? ".zh-CN" : ""}.png`);
    const card = readFileSync(new URL(`../public${meta.socialImage.src}`, import.meta.url));
    assert.deepEqual([card.readUInt32BE(16), card.readUInt32BE(20)], [1200, 630]);
    const figures = [...text.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
    assert.equal(figures.length, 2);
    for (const [, src, width, height] of figures) {
      assert.ok(src.endsWith(`-${lang}.svg`));
      const svg = read(`../public${src}`);
      assert.ok(svg.includes(`viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text\b/);
      assert.match(svg, /<path\b/);
    }
  }
});
