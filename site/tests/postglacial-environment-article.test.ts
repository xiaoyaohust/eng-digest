import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref, personalTopicId } from "../src/data/personal.ts";

const slug = "environmental-change-after-the-last-glacial-maximum";
const en = readFileSync(new URL(`../src/content/personal/${slug}.md`, import.meta.url), "utf8");
const zh = readFileSync(new URL(`../src/content/translations/personal/${slug}.md`, import.meta.url), "utf8");
const chapter = "Chapter 4: The End of the Ice Age and the Beginnings of Settled Life";
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop code blocks, link targets, and markup.
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/\]\([^)]*\)/g, "]").replace(/<[^>]+>/g, "");

describe("Volume I, Chapter 4, Section 1: environment after the Last Glacial Maximum", () => {
  it("opens Chapter 4 in English with the full Chinese version as its translation", () => {
    const data = metadata(en);
    assert.equal(data.category, "china-history");
    assert.equal(data.topic, chapter);
    assert.equal(data.lang, "en");
    assert.equal(data.draft, false);
    assert.doesNotMatch(data.title + data.description, /[\u3400-\u9fff]/);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.equal(personalArticleHref({ id: slug, data }), `/personal/china-history/${slug}/`);
    assert.notEqual(personalTopicId(chapter), personalTopicId("Chapter 3: People and Subsistence in the Late Paleolithic"));
    const main = body(zh).split("## 一条时间线")[0];
    const characters = (main.match(/[\u3400-\u9fff]/g) ?? []).length;
    assert.ok(characters >= 6000 && characters <= 11000, `Chinese length ${characters}`);
  });

  it("keeps the two languages aligned block by block, with the same sources and timeline", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("<details>")) return "titles";
      if (/^1\./.test(block)) return "timeline";
      if (block.startsWith("```")) return "relations";
      if (block.startsWith("- ")) return "sources";
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1].replace(/^\/zh\//, "/"));
    assert.deepEqual(links(en), links(zh));
    assert.equal((zh.match(/^\d+\. 距今/gm) ?? []).length, 12);
    assert.equal((en.match(/^\d+\. (?:About|Around) /gm) ?? []).length, 12);
    for (const text of [en, zh]) assert.equal((text.match(/<li>/g) ?? []).length, 5);
  });

  it("ships five bilingual figures with reserved space and two 1200x630 social cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/postglacial-environment\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.equal(enFigures.length, 5);
    assert.deepEqual(enFigures.map(f => f.slice(0, 3)), zhFigures.map(f => f.slice(0, 3)));
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text/);
    }
    for (const text of [en, zh]) {
      assert.equal((text.match(/<figcaption>/g) ?? []).length, 11);
      const image = metadata(text).socialImage;
      assert.equal(image.width, 1200);
      assert.equal(image.height, 630);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.readUInt32BE(16), 1200);
      assert.equal(png.readUInt32BE(20), 630);
    }
    assert.equal((en.match(/<span lang="zh-CN">/g) ?? []).length, 5);
    assert.equal((zh.match(/<span lang="en">/g) ?? []).length, 5);
    assert.ok(existsSync(new URL("../scripts/illustrations/postglacial/generate.py", import.meta.url)));
  });

  it("marks disputed points and keeps narrative prose free of dashes and filler", () => {
    assert.equal((zh.match(/【史料\/考古存在争议】/g) ?? []).length, 5);
    assert.equal((en.match(/\[Disputed evidence\]/g) ?? []).length, 5);
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en).toLowerCase(), /\b(really|truly|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|leverage|delve|ecosystem|paradigm|landscape|journey|roadmap|north star|double down|move the needle)\b/);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|震惊|万万没想到|真相竟然/);
  });
});
