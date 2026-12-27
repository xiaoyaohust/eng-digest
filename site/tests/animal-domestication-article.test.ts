import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "domestication-of-pigs-dogs-and-other-animals";
const sections = ["millet-farming-in-the-yellow-river-basin", "rice-farming-in-the-yangtze-river-basin", slug];
const chapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
const article = (id: string, zh = false) =>
  readFileSync(new URL(`../src/content/${zh ? "translations/" : ""}personal/${id}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "").trim();
const narrative = (text: string) => body(text).split(/^## (?:一条时间线|A timeline)$/m)[0]
  .replace(/<(figure|details)>[\s\S]*?<\/\1>/g, "").replace(/\[[^\]]+\]\([^)]+\)/g, "");

const en = article(slug);
const zh = article(slug, true);

describe("Volume I, Chapter 5, Section 3", () => {
  it("joins Chapter 5 in reading order using an English title and summary", () => {
    const entries = sections.map(id => {
      const data = metadata(article(id));
      assert.equal(data.category, "china-history");
      assert.equal(data.topic, chapter);
      assert.equal(data.lang, "en");
      assert.equal(data.draft, false);
      return { id, data: { ...data, date: new Date(data.date) } };
    });
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.doesNotMatch(entries[2].data.title + entries[2].data.description, /\p{Script=Han}/u);
    const groups = groupByLatestArticle(entries, entry => entry.data.topic);
    assert.equal(groups.length, 1);
    const [[topic, articles]] = groups;
    assert.equal(articles[0].id, slug);
    assert.deepEqual(personalTopicReadingOrder("china-history", topic, articles).map(entry => entry.id), sections);
  });

  it("keeps prose blocks, citations, titles and timeline entries aligned between languages", () => {
    const outline = (text: string) => body(text).split(/\n\s*\n/).map(block =>
      block.match(/^(?:## |<figure>|<details>|1\. |```text|- )/)?.[0] ?? "paragraph");
    const links = (text: string) => [...body(text).matchAll(/\]\(([^)]+)\)/g)]
      .map(match => match[1].replace(/^\/zh\//, "/"));
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(links(en), links(zh));
    assert.equal((en.match(/^\d+\. About /gm) ?? []).length, 14);
    assert.equal((zh.match(/^\d+\. 距今/gm) ?? []).length, 14);
    const wordCount = (narrative(zh).match(/\p{Script=Han}/gu) ?? []).length;
    assert.ok(wordCount >= 6000 && wordCount <= 10000, `Chinese narrative length: ${wordCount}`);
    const disputes = (zh.match(/【史料\/考古存在争议】/g) ?? []).length;
    assert.ok(disputes >= 7);
    assert.equal((en.match(/\[Disputed evidence\]/g) ?? []).length, disputes);
    for (const text of [en, zh]) assert.equal((text.match(/<li>/g) ?? []).length, 5);
  });

  it("uses five outlined figures and a 1200 by 630 social image for each language", () => {
    const dimensions: string[][][] = [];
    for (const [language, text, caption] of [["en", en, "zh-CN"], ["zh", zh, "en"]]) {
      const figures = [...text.matchAll(/<img src="(\/images\/personal\/animal-domestication\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.equal(figures.length, 5);
      assert.equal(text.split(`<span lang="${caption}">`).length - 1, 5);
      dimensions.push(figures.map(([, , name, , width, height]) => [name, width, height]));
      for (const [, path, , suffix, width, height] of figures) {
        assert.equal(suffix, language);
        const svg = readFileSync(new URL(`../public${path}`, import.meta.url), "utf8");
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.doesNotMatch(svg, /<text\b/);
      }
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/images/personal/animal-domestication/social-${language}.png`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    assert.deepEqual(dimensions[0], dimensions[1]);
  });

  it("uses no banned punctuation or stock phrases in narrative, captions or timeline", () => {
    const prose = (text: string) => body(text).replace(/\]\([^)]+\)/g, "]").replace(/<[^>]+>/g, "");
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - |\p{L}-\p{L}/u);
    assert.doesNotMatch(prose(en), /\b(really|truly|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|leverage|delve|ecosystem|paradigm|landscape|journey|roadmap|north star|double down|move the needle|TL;DR|bottom line|key takeaway)\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|震惊|万万没想到|真相竟然|不是[^。]*而是/);
  });
});
