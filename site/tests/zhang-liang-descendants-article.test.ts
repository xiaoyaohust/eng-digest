import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "zhang-liang-descendants";
const folder = "/images/personal/zhang-liang-descendants";
const en = readFileSync(new URL(`../src/content/personal/${slug}.md`, import.meta.url), "utf8");
const zh = readFileSync(new URL(`../src/content/translations/personal/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop figures, link targets, markup, table rules, and list markers.
const prose = (text: string) => body(text)
  .replace(/<figure>[\s\S]*?<\/figure>/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|(?: --- \|)+$/gm, "")
  .replace(/^- /gm, "");
const captions = (text: string) => [...text.matchAll(/<figcaption>([^<]+)<\/figcaption>/g)].map(match => match[1]);
const alts = (text: string) => [...text.matchAll(/ alt="([^"]+)"/g)].map(match => match[1]);
const summary = (text: string) => {
  const data = metadata(text);
  return [data.title, data.description, data.socialTitle, data.socialDescription, data.socialImage.alt];
};
const everything = (text: string) => [...summary(text), prose(text), ...captions(text), ...alts(text)];
const figureNames = ["trajectory", "lineages", "texts"];

describe("History Talks: the descendants of Zhang Liang", () => {
  it("publishes an English original in History Talks with a Chinese translation of the planned length", () => {
    const data = metadata(en);
    assert.equal(data.category, "history-talks");
    assert.equal(data.lang, "en");
    assert.equal(data.draft, false);
    assert.doesNotMatch(data.title + data.description, /[\u3400-\u9fff]/);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.equal(personalArticleHref({ id: slug, data }), `/personal/history-talks/${slug}/`);
    const main = prose(zh).split("## 参考资料")[0];
    const characters = (main.match(/[\u3400-\u9fff]/g) ?? []).length;
    assert.ok(characters >= 2400 && characters <= 3500, `Chinese length ${characters}`);
  });

  it("keeps the two languages aligned block by block, with the same sources", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("| ")) return `table ${block.split("\n").length}`;
      if (block.startsWith("- ")) return `sources ${block.split("\n").length}`;
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    assert.equal(links(en).length, 25);
  });

  it("ships three outlined bilingual figures in the same places", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/zhang-liang-descendants\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return { name: match[2], width: match[4], height: match[5], src: match[1] }; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.deepEqual(enFigures.map(figure => figure.name), figureNames);
    assert.deepEqual(zhFigures.map(figure => figure.name), figureNames);
    for (const { width, height, src } of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text/);
    }
    const positions = (text: string) => body(text).split(/\n## /).map(section => (section.match(/<figure>/g) ?? []).length);
    assert.deepEqual(positions(en), positions(zh));
    for (const text of [en, zh]) assert.equal(captions(text).length, 3);
    assert.ok(existsSync(new URL("../scripts/illustrations/zhang-liang-descendants/generate.py", import.meta.url)));
  });

  it("points each language at its own 1200 by 630 PNG share card", () => {
    for (const [text, lang] of [[en, "en"], [zh, "zh"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `${folder}/social-${lang}.png`);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.toString("latin1", 1, 4), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
      assert.deepEqual([image.width, image.height], [1200, 630]);
    }
  });

  it("keeps the checked dates, corrections, and doubts in both languages", () => {
    assert.equal(180 - 62, 118);
    assert.equal(132 - 83 + 1, 50);
    assert.equal(62 + 50 - 1, 111); // there is no year zero
    for (const [chinese, english] of [
      ["一百一十八年", "118 years"],
      ["一百一十一年", "111 years"],
      ["坐与门大夫谋杀故楚内史，当死，赎为城旦，国除", "plotting with his gate officer to murder the former clerk of the capital of Chu"],
      ["功臣表作五年，张良传作三年", "the fifth year in its table and the third year in its biography"],
      ["良玄孙之子阳陵公乘千秋诏复家", "son of Liang's great great grandson"],
      ["无缘徙蜀也", "had no reason to move to Shu"],
      ["两部书都没有提张良", "Neither mentions Zhang Liang"],
      ["取张良玄孙道陵", "took Daoling, great great grandson of Zhang Liang"],
      ["八世孙", "eighth generation"],
      ["九世祖良", "ancestor in the ninth generation"],
      ["这一点没有直接证据", "There is no direct proof"],
      ["不能说证实", "It is not proven"],
    ]) {
      assert.ok(zh.includes(chinese), chinese);
      assert.ok(en.includes(english), english);
    }
    assert.doesNotMatch(zh, /原楚|楚业/);
  });

  it("keeps all visible text free of dashes, semicolons, and filler", () => {
    for (const text of [en, zh]) {
      for (const part of everything(text)) assert.doesNotMatch(part, /[—–‑‐−;；-]/);
      assert.doesNotMatch(everything(text).join("\n"), /\bAI\b|截图|聊天记录|对话|提问者|screenshot|chat log/i);
    }
    const english = everything(en).join("\n").toLowerCase();
    assert.doesNotMatch(english, /\b(delv\w*|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|in this digital age|at the end of the day|outside the box|conclusion:|in short|worth noting|what's important|levers?|key takeaways?|actually|nowhere near|pretty much|fine|noticeably|a lot|tl;dr|short version|bottom line)\b/);
    assert.doesNotMatch(everything(zh).join("\n"), /你的这个观察|其实非常复杂|很能说明问题|真正的问题在于|不仅是|更是|从某种意义上|值得注意的是|让我们把时间|历史告诉我们|简而言之|总结：|结论：|TL;DR|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|不是[^，。]{0,20}，?而是|既不是.{1,20}也不是/);
  });
});
