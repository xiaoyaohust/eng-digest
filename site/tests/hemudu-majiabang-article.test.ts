import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { it } from "node:test";
import { parse } from "yaml";
import { personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "hemudu-majiabang-and-the-lower-yangtze";
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const previous = ["peiligang-cishan-and-xinglongwa-cultures", "jiahu-and-early-farming-villages"];
const figures = ["map", "houses", "fields", "objects", "lineages"];

function readArticle(id: string, locale = "en") {
  const directory = locale === "zh" ? "translations/personal" : "personal";
  const markdown = readFileSync(new URL(`../src/content/${directory}/${id}.md`, import.meta.url), "utf8");
  const [, header, body] = markdown.split(/^---$/m);
  return { data: parse(header), body: body.trim() };
}

const en = readArticle(slug);
const zh = readArticle(slug, "zh");

it("adds a third article in the existing chapter and follows Jiahu in both languages", () => {
  for (const locale of ["en", "zh"]) {
    const ids = [...previous, slug];
    const entries = ids.map(id => {
      const { data } = readArticle(id, locale);
      assert.equal(data.topic, chapter);
      assert.equal(data.category, "china-history");
      assert.equal(data.lang, locale === "zh" ? "zh-CN" : "en");
      assert.equal(data.draft, false);
      return { id, data: { title: data.title, date: new Date(data.date) } };
    });
    assert.deepEqual(personalTopicReadingOrder("china-history", chapter, entries.reverse()).map(({ id }) => id), ids);
  }
});

it("matches the translation in structure, sources, figure captions, and chronology", () => {
  const outline = (body: string) => body.split(/\n\s*\n/).map(block =>
    block.match(/^(## |<figure>|<details>|\d+\. |- |\[\w+\]:|\*\*(?=[^*]+\*\*$))/)?.[1] ?? "paragraph");
  assert.deepEqual(outline(en.body), outline(zh.body));
  const pattern = /\[[^\]\n]+\]\[([a-z]+)\]/g;
  const cited = (body: string) => [...body.matchAll(pattern)].map(([, id]) => id);
  assert.deepEqual(cited(en.body), cited(zh.body));
  const definitions = (body: string) => [...body.matchAll(/^\[([a-z]+)\]: (https?:\/\/\S+)$/gm)].map(([, id, url]) => [id, url]);
  assert.deepEqual(definitions(en.body), definitions(zh.body));
  assert.deepEqual(new Set(cited(en.body)), new Set(definitions(en.body).map(([id]) => id)));

  for (const { body } of [en, zh]) {
    assert.equal([...body.matchAll(/^\d+\. /gm)].length, 11);
    assert.equal([...body.matchAll(/<li>/g)].length, 5);
  }
  assert.equal([...en.body.matchAll(/\[Disputed evidence\]/g)].length, 6);
  assert.equal([...zh.body.matchAll(/【史料\/考古存在争议】/g)].length, 6);
  const captions = (body: string) => [...body.matchAll(/<figcaption>([^<>]+)<br><span lang="[^"]+">([^<>]+)<\/span><\/figcaption>/g)];
  assert.equal(captions(en.body).length, figures.length);
  assert.deepEqual(captions(en.body).map(([, first, second]) => [second, first]),
    captions(zh.body).map(([, first, second]) => [first, second]));
});

it("publishes five outlined figures per language and full size localized social previews", () => {
  for (const [locale, { data, body }] of [["en", en], ["zh", zh]] as const) {
    const images = [...body.matchAll(/<img src="(\/images\/personal\/hemudu-majiabang\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)" alt="[^"]+"/g)];
    assert.deepEqual(images.map(([, , name]) => name), figures);
    for (const [, src, , suffix, width, height] of images) {
      assert.equal(suffix, locale);
      assert.equal(width, "720");
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.match(svg, /<use href="#g\w+"/);
      assert.doesNotMatch(svg, /<text\b/);
    }
    const { src, width, height } = data.socialImage;
    assert.equal(src, `/images/personal/hemudu-majiabang/social-${locale}.png`);
    assert.deepEqual([width, height], [1200, 630]);
    const png = readFileSync(new URL(`../public${src}`, import.meta.url));
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
});

it("meets the Chinese length range and keeps stock phrases and dashes out of the prose", () => {
  const prose = (body: string) => body
    .replace(/^\[\w+\]: .*$/gm, "")
    .replace(/\]\[[\w]+\]|\]\([^)]*\)/g, "]")
    .replace(/<[^>]+>/g, "");
  for (const { body } of [en, zh]) {
    assert.doesNotMatch(prose(body), /[—–‑]|--| - |\p{L}-\p{L}/u);
    assert.doesNotMatch(prose(body), /\b(really|truly|actually|significantly|clearly|nowhere near|pretty much|leverage|delve|landscape|journey|TL;DR|bottom line|key takeaway)\b/i);
    assert.doesNotMatch(prose(body), /简而言之|总而言之|综上所述|总之|震惊|万万没想到|真相竟然|不是[^。]*而是/);
  }
  const narrative = prose(zh.body.split("## 一条时间线")[0]
    .replace(/<(figure|details)>[\s\S]*?<\/\1>/g, "")
    .replace(/ \[[^\]\n]+\]\[[a-z]+\]/g, ""));
  const characters = [...narrative.matchAll(/\p{Script=Han}/gu)].length;
  assert.ok(characters >= 6000 && characters <= 10000, `Chinese narrative has ${characters} Han characters`);
});
