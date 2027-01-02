import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { it } from "node:test";
import { parse } from "yaml";

const slug = "gao-huan-and-yuwen-tai";
const assetRoot = "/images/personal/gao-huan-yuwen-tai";
const diagrams = ["timeline", "transmission", "portraits"];

function readArticle(language: "en" | "zh") {
  const directory = language === "zh" ? "translations/personal" : "personal";
  const path = new URL(`../src/content/${directory}/${slug}.md`, import.meta.url);
  const [, frontmatter, markdown] = readFileSync(path, "utf8").split(/^---$/m);
  return { metadata: parse(frontmatter), markdown: markdown.trim(), language };
}

const en = readArticle("en");
const zh = readArticle("zh");
const references = /\[[^\]\n]+\]\[([a-z]+)\]/g;
const definitions = /^\[([a-z]+)\]: (https:\/\/\S+)$/gm;
const figures = /<figure>\s*<img src="([^"]+)" width="(\d+)" height="(\d+)" alt="([^"]+)"[^>]*>\s*<figcaption>([\s\S]+?)<\/figcaption>\s*<\/figure>/g;
const publicAsset = (path: string) => new URL(`../public${path}`, import.meta.url);

function outline(markdown: string) {
  return markdown.split(/\n\s*\n/).map((block) => {
    if (block.startsWith("## ")) return "section";
    if (block.startsWith("<figure>")) return "figure";
    if (/^\d+\. /.test(block)) return `sources ${block.split("\n").length}`;
    if (/^\[\w+\]: /.test(block)) return "definitions";
    return "paragraph";
  });
}

it("publishes the two editions in History Talks with matching sections, citations, and figure placement", () => {
  assert.equal(en.metadata.category, "history-talks");
  assert.equal(en.metadata.lang, "en");
  assert.equal(zh.metadata.lang, "zh-CN");
  assert.equal(en.metadata.draft, false);
  assert.equal(zh.metadata.draft, false);
  assert.deepEqual(outline(en.markdown), outline(zh.markdown));
  assert.equal(outline(en.markdown).filter((block) => block === "section").length, 6);

  const citations = (markdown: string) => [...markdown.matchAll(references)].map(([, key]) => key);
  const sources = (markdown: string) => [...markdown.matchAll(definitions)].map(([, key, url]) => [key, url]);
  assert.deepEqual(citations(en.markdown), citations(zh.markdown));
  assert.deepEqual(sources(en.markdown), sources(zh.markdown));
  assert.deepEqual(new Set(citations(en.markdown)), new Set(sources(en.markdown).map(([key]) => key)));
});

it("supplies three localized outlined SVGs and a 1200 by 630 PNG preview for each edition", () => {
  for (const { metadata, markdown, language } of [en, zh]) {
    const images = [...markdown.matchAll(figures)].filter(([, path]) => path.endsWith(".svg"));
    assert.deepEqual(images.map(([, path]) => path), diagrams.map((name) => `${assetRoot}/${name}-${language}.svg`));
    for (const [, path, width, height, alt, caption] of images) {
      assert.ok(alt.trim() && caption.trim());
      const svg = readFileSync(publicAsset(path), "utf8");
      assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.ok(svg.includes(`xml:lang="${metadata.lang}"`));
      assert.match(svg, /<use href="#g[0-9a-f]+"/);
      assert.doesNotMatch(svg, /<text\b/);
    }

    const { src, width, height } = metadata.socialImage;
    assert.equal(src, `${assetRoot}/social-${language}.png`);
    assert.deepEqual([width, height], [1200, 630]);
    const png = readFileSync(publicAsset(src));
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
});

const bannedChinese = /你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|这不仅是[^。！？\n]*更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结[:：]|不是[^。！？\n]*而是|既不是[^。！？\n]*也不是|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底/u;
const bannedEnglish = /\b(?:delve into|promote|leverage|really|truly|unlock|navigate|embrace|elevate|revolutionize|groundbreaking|game-changing|robust|landscape|paradigm|ecosystem|journey|roadmap|in this digital age|at the end of the day|think outside the box|in short|it['’]s worth noting|what['’]s important is|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot|short version|bottom line)\b|\bConclusion:|\bTL;DR/i;

it("keeps prohibited wording and punctuation out of the visible body and meets the Chinese length range", () => {
  for (const { markdown } of [en, zh]) {
    const prose = markdown
      .replace(definitions, "")
      .replace(references, (link) => link.slice(1, link.indexOf("][")))
      .replace(/<[^>]+>/g, "");
    assert.doesNotMatch(prose, /[\p{Dash_Punctuation}\u00ad\u2212;；]/u);
    assert.doesNotMatch(prose, bannedChinese);
    assert.doesNotMatch(prose, bannedEnglish);
  }

  const chineseNarrative = zh.markdown.split("\n## 参考资料")[0]
    .replace(figures, "").replace(references, "");
  const count = [...chineseNarrative.matchAll(/\p{Script=Han}/gu)].length;
  assert.ok(count >= 2500 && count <= 3800, `Chinese narrative contains ${count} Han characters`);
});
