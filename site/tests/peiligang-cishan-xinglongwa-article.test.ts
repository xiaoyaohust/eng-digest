import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { it } from "node:test";
import { parse } from "yaml";
import { personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "peiligang-cishan-and-xinglongwa-cultures";
const article = (locale: string) => {
  const directory = locale === "zh" ? "translations/personal" : "personal";
  const markdown = readFileSync(new URL(`../src/content/${directory}/${slug}.md`, import.meta.url), "utf8");
  const [, header, body] = markdown.split(/^---$/m);
  return { body: body.trim(), data: parse(header) };
};
const en = article("en");
const zh = article("zh");
const match = (body: string, pattern: RegExp) => [...body.matchAll(pattern)];

it("aligns the translation, citations, disputed findings, and timeline", () => {
  const outline = (text: string) => text.split(/\n\s*\n/).map(block =>
    block.match(/^(## |<figure>|<details>|\d+\. |\| |- )/)?.[1] ?? "paragraph");
  const citations = (text: string) => match(text, /\]\(([^)]+)\)/g)
    .map(([, href]) => href.replace(/^\/zh\//, "/"));
  assert.deepEqual(outline(zh.body), outline(en.body));
  assert.deepEqual(citations(zh.body), citations(en.body));
  assert.equal(match(zh.body, /^\d+\. /gm).length, 13);
  assert.equal(match(en.body, /\[Disputed evidence\]/g).length, match(zh.body, /【史料\/考古存在争议】/g).length);
  for (const { body } of [en, zh]) assert.equal(match(body, /<li>/g).length, 5);

  const narrative = zh.body.split("## 一条时间线")[0]
    .replace(/<(figure|details)>[\s\S]*?<\/\1>/g, "").replace(/\[[^\]]+\]\([^)]+\)/g, "");
  const characters = match(narrative, /\p{Script=Han}/gu).length;
  assert.ok(characters >= 6000 && characters <= 10000, `Chinese narrative has ${characters} Han characters`);
});

it("opens Chapter 6 and has five paired outlined figures and two correctly sized social cards", () => {
  const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
  const figures = [];
  for (const [locale, { data, body }, language] of [["en", en, "en"], ["zh", zh, "zh-CN"]] as const) {
    assert.deepEqual([data.category, data.topic, data.lang, data.draft], ["china-history", chapter, language, false]);
    const images = match(body, /<img src="(\/images\/personal\/peiligang-cishan-xinglongwa\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g);
    assert.equal(images.length, 5);
    figures.push(images.map(([, , name, , width, height]) => [name, width, height]));
    assert.equal(match(body, /<figcaption>[^\n]+<span lang="(?:en|zh-CN)">[^\n]+<\/span><\/figcaption>/g).length, 5);
    for (const [, src, , suffix, width, height] of images) {
      assert.equal(suffix, locale);
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text\b/);
    }
    const image = data.socialImage;
    assert.equal(image.src, `/images/personal/peiligang-cishan-xinglongwa/social-${locale}.png`);
    assert.deepEqual([image.width, image.height], [1200, 630]);
    const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
  assert.deepEqual(figures[0], figures[1]);
});

it("keeps banned punctuation and stock phrases out of both languages", () => {
  for (const { body } of [en, zh]) {
    const prose = body.replace(/\]\([^)]+\)/g, "]").replace(/<[^>]+>/g, "")
      .replace(/^\|[\s|:-]+\|$/gm, "");
    assert.doesNotMatch(prose, /[—–‑]|--| - |\p{L}-\p{L}/u);
    assert.doesNotMatch(prose, /\b(really|truly|actually|significantly|clearly|nowhere near|pretty much|leverage|delve|landscape|journey|TL;DR|bottom line|key takeaway)\b/i);
    assert.doesNotMatch(prose, /简而言之|总而言之|综上所述|总之|震惊|万万没想到|真相竟然|不是[^。]*而是/);
  }
});

it("lists Chapter 6 in book order as later sections are added", () => {
  const section = (id: string, day: number) => ({ id, data: { title: id, date: new Date(Date.UTC(2027, 0, day)) } });
  const listed = personalTopicReadingOrder("china-history", en.data.topic, [section("jiahu", 2), section("peiligang", 1)]);
  assert.deepEqual(listed.map(entry => entry.id), ["peiligang", "jiahu"]);
});
