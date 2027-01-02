import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "spacetime-and-higher-dimensions";
const imageRoot = `/images/personal/${slug}`;
const figures = [
  ["lineage", 666],
  ["search", 710],
  ["projection", 550],
] as const;

const editions = (["en", "zh"] as const).map((lang) => {
  const prefix = lang === "zh" ? "translations/" : "";
  const file = readFileSync(new URL(`../src/content/${prefix}personal/${slug}.md`, import.meta.url), "utf8");
  const [, metadata, body] = file.split(/^---\n/m);
  return { lang, data: parse(metadata), body };
});

function blocks(body: string) {
  return body.replace(/^<\/?div\b[^>]*>$/gm, "").trim().split(/\n\s*\n/).map((block) => {
    if (block.startsWith("## ")) return "heading";
    if (block.startsWith("<figure>")) return "figure";
    if (block.startsWith("| ")) return `table ${block.split("\n").map(row => row.split("|").length - 2).join(",")}`;
    if (block.startsWith("- ")) return `references ${block.split("\n").length}`;
    return "paragraph";
  });
}

// Exclude URLs, Markdown syntax, and HTML attributes other than accessible text.
function visibleBody(body: string) {
  const accessibleText = Array.from(body.matchAll(/ (?:alt|aria-label)="([^"]+)"/g), match => match[1]);
  return [
    body.replace(/^\|(?:\s*-+\s*\|)+$/gm, "").replace(/^- /gm, "")
      .replace(/\]\(https?:\/\/[^)]+\)/g, "]").replace(/<[^>]+>/g, ""),
    ...accessibleText,
  ].join("\n");
}

function tableDimensions(body: string) {
  return Array.from(body.matchAll(/^\| [^|]+\| [^|]+\| (\d+) \|/gm), match => Number(match[1]));
}

function publicFile(path: string) {
  return readFileSync(new URL(`../public${path}`, import.meta.url));
}

const bannedPunctuation = /[\p{Pd}\u00ad\u2212;；]/u;
const bannedEnglish = /\b(?:delve into|promote|leverage|really|truly|unlock|navigate|embrace|elevate|revolutionize|groundbreaking|game.changing|robust|landscape|paradigm|ecosystem|journey|roadmap|in this digital age|at the end of the day|think outside the box|in short|it['’]s worth noting|what['’]s important is|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot|short version|bottom line|AI|screenshot|chat log)\b|\bconclusion\s*:/i;
const bannedChinese = /你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|这不仅是[^。]*更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结：|不是[^。]*而是|既不是[^。]*也不是|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|截图|聊天记录|提问者/;

describe("History Talks: spacetime and higher dimensions", () => {
  const [english, chinese] = editions;
  it("publishes both editions under the existing History Talks route", () => {
    assert.equal(english.data.lang, "en");
    assert.equal(english.data.category, "history-talks");
    assert.equal(personalArticleHref({ id: slug, data: english.data }), `/personal/history-talks/${slug}/`);
    assert.equal(chinese.data.lang, "zh-CN");
    for (const edition of editions) assert.equal(edition.data.draft, false);
    const article = visibleBody(chinese.body.split("## 参考资料")[0].replace(/<figure>[\s\S]*?<\/figure>/g, "").replace(/ (?:alt|aria-label)="[^"]+"/g, ""));
    const characters = (article.match(/\p{Script=Han}/gu) ?? []).length;
    assert.ok(characters >= 2500 && characters <= 3800, `Chinese length: ${characters}`);
  });

  it("keeps the section, paragraph, table, figure, and source order aligned", () => {
    assert.deepEqual(blocks(english.body), blocks(chinese.body));
    const sources = (body: string) => Array.from(body.matchAll(/\]\((https:\/\/[^)]+)\)/g), m => m[1]);
    assert.deepEqual(sources(english.body), sources(chinese.body));
    for (const { body } of editions) {
      assert.deepEqual(tableDimensions(body), [4, 5, 26, 10, 11]);
      for (const anchor of ["1905", "1908", "1915", "1919", "1921", "1926", "1995", "GW150914", "GW170817", "38.6", "1884"]) {
        assert.ok(body.includes(anchor), `Missing evidence marker ${anchor}`);
      }
    }
  });

  for (const { lang, body, data } of editions) {
    it(`ships three outlined ${lang} SVGs with captions and a 1200 by 630 share card`, () => {
      const imageTags = Array.from(body.matchAll(/<img src="([^"]+)" width="960" height="(\d+)"[^>]+ alt="[^"]+">/g));
      assert.deepEqual(imageTags.map(m => [m[1], Number(m[2])]), figures.map(([name, height]) => [
        `${imageRoot}/${name}-${lang}.svg`, height,
      ]));
      assert.equal(Array.from(body.matchAll(/<figcaption>[^<]+<\/figcaption>/g)).length, figures.length + 2);
      for (const [, path, height] of imageTags) {
        const svg = publicFile(path).toString("utf8");
        assert.match(svg, new RegExp(`width="960" height="${height}" viewBox="0 0 960 ${height}"`));
        assert.match(svg, /<title id="title">[^<]+<\/title>/);
        assert.doesNotMatch(svg, /<text\b/);
      }

      const { src, width, height } = data.socialImage;
      assert.equal(src, `${imageRoot}/share-${lang}.png`);
      assert.deepEqual([width, height], [1200, 630]);
      const image = publicFile(src);
      assert.equal(image.toString("hex", 0, 8), "89504e470d0a1a0a");
      assert.deepEqual([image.readUInt32BE(16), image.readUInt32BE(20)], [width, height]);
    });

    it(`keeps public ${lang} text free of the forbidden punctuation and phrases`, () => {
      const labels = figures.flatMap(([name]) => [
        ...publicFile(`${imageRoot}/${name}-${lang}.svg`).toString("utf8")
          .matchAll(/aria-label="([^"]+)"|<(?:title|desc) id="[^"]+">([^<]+)</g),
      ].map(match => match[1] ?? match[2]));
      const text = [data.title, data.description, data.socialImage.alt, visibleBody(body), ...labels].join("\n");
      assert.doesNotMatch(text, bannedPunctuation);
      assert.doesNotMatch(text, bannedEnglish);
      assert.doesNotMatch(text, bannedChinese);
    });
  }
});
