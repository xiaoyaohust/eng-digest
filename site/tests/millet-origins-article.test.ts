import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle } from "../src/lib/contentOrdering.ts";
import { personalArticleHref, personalTopicId } from "../src/data/personal.ts";

const slug = "millet-farming-in-the-yellow-river-basin";
const previous = "early-holocene-settlements-and-mobility";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/personal/${slug}.md`);
const zh = read(`../src/content/translations/personal/${slug}.md`);
const chapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
const previousChapter = "Chapter 4: The End of the Ice Age and the Beginnings of Settled Life";
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop code blocks, link targets, and markup.
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/\]\([^)]*\)/g, "]").replace(/<[^>]+>/g, "");

describe("Volume I, Chapter 5, Section 1: millet farming in the Yellow River basin", () => {
  it("opens Chapter 5 after Chapter 4, in English with the full Chinese version as its translation", () => {
    const data = metadata(en);
    const fourth = metadata(read(`../src/content/personal/${previous}.md`));
    assert.equal(data.category, "china-history");
    assert.equal(data.topic, chapter);
    assert.equal(fourth.topic, previousChapter);
    assert.notEqual(personalTopicId(chapter), personalTopicId(previousChapter));
    assert.equal(data.lang, "en");
    assert.equal(data.draft, false);
    assert.doesNotMatch(data.title + data.description, /[\u3400-\u9fff]/);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.equal(personalArticleHref({ id: slug, data }), `/personal/china-history/${slug}/`);
    // The newest article leads the column, so Chapter 5 comes first and links back to Chapter 4.
    const entries = [{ id: previous, data: { ...fourth, date: new Date(fourth.date) } }, { id: slug, data: { ...data, date: new Date(data.date) } }];
    const groups = groupByLatestArticle(entries, (entry) => entry.data.topic);
    assert.deepEqual(groups.map(([topic, articles]) => [topic, articles.map((entry) => entry.id)]), [[chapter, [slug]], [previousChapter, [previous]]]);
    assert.match(body(en), /Section 1, \*The Formation of Foxtail and Broomcorn Millet Farming in the Yellow River Basin\*/);
    assert.match(body(zh), /第一节《黄河流域粟、黍农业的形成》/);
    const main = body(zh).split("## 一条时间线")[0];
    const characters = (main.match(/[\u3400-\u9fff]/g) ?? []).length;
    assert.ok(characters >= 6000 && characters <= 10000, `Chinese length ${characters}`);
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
    assert.ok(links(en).includes(`/personal/china-history/${previous}/`));
    assert.equal((zh.match(/^\d+\. 距今/gm) ?? []).length, 11);
    assert.equal((en.match(/^\d+\. About /gm) ?? []).length, 11);
    for (const text of [en, zh]) assert.equal((text.match(/<li>/g) ?? []).length, 5);
    const relations = (text: string) => (text.match(/```text\n([\s\S]*?)```/)?.[1] ?? "").split("\n").length;
    assert.equal(relations(en), relations(zh));
  });

  it("ships five bilingual figures with reserved space and two 1200x630 social cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/millet-origins\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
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
    assert.ok(existsSync(new URL("../scripts/illustrations/millet-origins/generate.py", import.meta.url)));
  });

  it("marks disputed points and keeps narrative prose free of dashes and filler", () => {
    assert.equal((zh.match(/【史料\/考古存在争议】/g) ?? []).length, 6);
    assert.equal((en.match(/\[Disputed evidence\]/g) ?? []).length, 6);
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    // No hyphenated compounds in English prose; personal names keep their own spelling.
    assert.doesNotMatch(prose(en).replace(/Shelach-Lavi/g, ""), /\w-\w/);
    assert.doesNotMatch(prose(en).toLowerCase(), /\b(really|truly|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|leverage|delve|ecosystem|paradigm|landscape|journey|roadmap|north star|double down|move the needle|tl;dr|bottom line|key takeaway)\b/);
    assert.doesNotMatch(prose(en), /\bisn't about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|震惊|万万没想到|真相竟然|不是[^。]*而是/);
  });
});
