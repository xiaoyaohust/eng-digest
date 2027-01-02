import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import sharp from "sharp";
import { visit } from "unist-util-visit";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "the-many-ages-of-the-three-kingdoms";
const content = new URL("../src/content/", import.meta.url);
const assets = new URL("../public/images/personal/three-kingdoms-text-and-history/", import.meta.url);
const figures = ["offices", "routes", "genealogy", "dates", "evidence"];

function readArticle(collection: string) {
  const source = readFileSync(new URL(`${collection}/personal/${slug}.md`.replace(/^\//, ""), content), "utf8");
  const [, yaml, body] = source.split(/^---\n/m);
  const tree = fromMarkdown(body);
  const prose: string[] = [];
  const sources: string[] = [];
  const illustrations: string[] = [];
  visit(tree, "text", (node) => { prose.push(node.value); });
  visit(tree, "link", (node) => { sources.push(node.url); });
  visit(tree, "html", (node) => {
    const rawCaption = node.value.match(/<figcaption>([\s\S]+?)<\/figcaption>/)?.[1];
    const caption = rawCaption?.replace(/<[^>]+>/g, "");
    const alt = node.value.match(/\balt="([^"]+)"/)?.[1];
    const src = node.value.match(/\bsrc="([^"]+)"/)?.[1];
    assert.ok(caption && alt && src, "Each figure has a localized caption and alt text");
    prose.push(caption, alt);
    illustrations.push(src);
  });
  return { data: parse(yaml), tree, prose: prose.join("\n"), illustrations, sources };
}

const en = readArticle("");
const zh = readArticle("translations");

describe("the Three Kingdoms essay", () => {
  it("uses the English article for the existing History Talks listing", () => {
    assert.equal(en.data.category, "history-talks");
    assert.equal(en.data.topic, undefined);
    assert.equal(personalArticleHref({ id: slug, data: en.data }), `/personal/history-talks/${slug}/`);
    assert.equal(en.data.lang, "en");
    assert.equal(zh.data.lang, "zh-CN");
    assert.equal(en.data.draft, false);
    assert.equal(zh.data.draft, false);
    assert.match(en.data.description, /^[A-Z]/);
    assert.match(zh.data.description, /^\p{Script=Han}/u);
  });

  it("retains matching narrative, timeline, sources, and figure positions", () => {
    const structure = (article: typeof en) => article.tree.children.map((node) =>
      node.type === "list" ? [node.type, node.children.length] : node.type);
    assert.deepEqual(structure(en), structure(zh));
    assert.equal(en.tree.children.filter((node) => node.type === "heading" && node.depth === 2).length, 9);
    assert.deepEqual(en.sources, zh.sources);
    assert.ok(en.sources.length >= 40);
    const hanCount = zh.prose.match(/\p{Script=Han}/gu)?.length ?? 0;
    assert.ok(hanCount >= 6000 && hanCount <= 10000, `Chinese length is ${hanCount} characters`);
  });

  it("avoids forbidden punctuation and phrases in both languages", () => {
    const disallowedEnglish = /\b(?:delve into|promote|leverage|really|truly|unlock|navigate|embrace|elevate|revolutionize|groundbreaking|robust|landscape|paradigm|ecosystem|journey|roadmap|in this digital age|at the end of the day|think outside the box|in short|it['’]s worth noting|what['’]s important is|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot|significantly|clearly|short version|bottom line)\b|conclusion:|this isn['’]t about[^.]*\.\s*it['’]s about/i;
    const disallowedChinese = /震惊|万万没想到|历史真相竟然是|你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|这不仅是[^。]*更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结[:：]|不是[^。]*而是|既不是[^。]*也不是|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底/;
    for (const article of [en, zh]) {
      const visible = [article.data.title, article.data.description, article.prose].join("\n");
      assert.doesNotMatch(visible, /[-\u00ad\u2010-\u2015\u2212;；]/u);
      assert.doesNotMatch(visible, disallowedEnglish);
      assert.doesNotMatch(visible, disallowedChinese);
    }
  });

  for (const [lang, article] of [["en", en], ["zh", zh]] as const) {
    it(`uses five outlined SVGs and a 1200 by 630 social card for ${lang}`, async () => {
      const prefix = "/images/personal/three-kingdoms-text-and-history/";
      assert.deepEqual(
        article.illustrations.filter((src) => src.endsWith(".svg")),
        figures.map((name) => `${prefix}${name}-${lang}.svg`),
      );
      assert.equal(article.illustrations.filter((src) => src.endsWith(".webp")).length, 7);
      for (const name of figures) {
        const svg = readFileSync(new URL(`${name}-${lang}.svg`, assets), "utf8");
        assert.match(svg, /<svg\b[^>]*viewBox="0 0 960 720"/);
        assert.match(svg, /<path\b/);
        assert.doesNotMatch(svg, /<(?:text|tspan|image|foreignObject)\b|\bhref\s*=/);
      }
      assert.equal(article.data.socialImage.src, `${prefix}share-${lang}.png`);
      const image = await sharp(readFileSync(new URL(`share-${lang}.png`, assets))).metadata();
      assert.deepEqual([image.width, image.height, image.format], [1200, 630, "png"]);
      assert.deepEqual([article.data.socialImage.width, article.data.socialImage.height], [1200, 630]);
    });
  }
});
