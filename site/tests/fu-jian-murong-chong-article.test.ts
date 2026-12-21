import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "fu-jian-and-murong-chong";
const en = readFileSync(new URL(`../src/content/personal/${slug}.md`, import.meta.url), "utf8");
const zh = readFileSync(new URL(`../src/content/translations/personal/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop figures, link targets, markup, and list markers.
const prose = (text: string) => body(text)
  .replace(/<figure>[\s\S]*?<\/figure>/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^- /gm, "");

describe("History Talks: Fu Jian and Murong Chong", () => {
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
    assert.ok(characters >= 2500 && characters <= 3800, `Chinese length ${characters}`);
  });

  it("keeps the two languages aligned block by block, with the same sources", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("> ")) return "quote";
      if (block.startsWith("- ")) return "sources";
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    assert.equal(links(en).length, 11);
  });

  it("ships three outlined bilingual figures in the same order, with the share cover among them", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/fu-jian-murong-chong\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.deepEqual(enFigures.map(f => f[0]), ["timeline", "settlement", "layers"]);
    assert.deepEqual(zhFigures.map(f => f[0]), ["timeline", "settlement", "layers"]);
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text/);
    }
    for (const text of [en, zh]) assert.equal((text.match(/<figcaption>/g) ?? []).length, 3);
    const cover = metadata(en).socialCover;
    assert.equal(cover.src, enFigures[1][3]);
    assert.ok(existsSync(new URL("../scripts/illustrations/fu-jian-murong-chong/generate.py", import.meta.url)));
  });

  it("quotes the Book of Jin passages verbatim in the Chinese version", () => {
    for (const quote of [
      "冲年十二，亦有龙阳之姿，坚又幸之。姊弟专宠，宫人莫进。",
      "“一雌复一雄，双飞入紫宫。”咸惧为乱。王猛切谏，坚乃出冲。",
      "古人兵交，使在其间。卿远来草创，得无劳乎？今送一袍，以明本怀。朕于卿恩分如何，而于一朝忽为此变！",
      "孤今心在天下，岂顾一袍小惠。苟能知命，便可君臣束手，早送皇帝，自当宽贷苻氏，以酬曩好，终不使既往之施独美于前。",
    ]) assert.ok(zh.includes(quote), quote);
    assert.doesNotMatch(zh, /符坚/);
  });

  it("keeps narrative prose free of dashes, semicolons, and filler", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑;；]|--|-/);
    assert.doesNotMatch(prose(en).toLowerCase(), /\b(delve|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game changing|robust|landscape|paradigm|ecosystem|journey|roadmap|in this digital age|at the end of the day|outside the box|conclusion:|in short|mental model|worth noting|what's important|lever|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot)\b/);
    assert.doesNotMatch(prose(zh), /你的观察|其实非常复杂|很能说明问题|真正的问题在于|不仅是|更是|从某种意义上|值得注意的是|让我们把时间|历史告诉我们|简而言之|总结：|结论：|综上所述|总而言之|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|不是.{1,12}而是|既不是.{1,12}也不是/);
  });
});
