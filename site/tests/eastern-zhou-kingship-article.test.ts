import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "eastern-zhou-kings-and-the-royal-title";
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
const figureNames = ["timeline", "order", "titles"];

describe("History Talks: the Zhou kings and the royal title", () => {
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
    assert.ok(characters >= 2800 && characters <= 3800, `Chinese length ${characters}`);
  });

  it("keeps the two languages aligned block by block, with the same table shape and sources", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("| ")) return `table ${block.split("\n").map(row => row.split("|").length).join(",")}`;
      if (block.startsWith("- ")) return `sources ${block.split("\n").length}`;
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    assert.equal(links(en).length, 32);
  });

  it("ships three outlined bilingual figures in the same places, with the share cover among them", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/eastern-zhou-kingship\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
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
    // One crop serves both share cards, so the cover figure needs the same height in both languages.
    assert.equal(metadata(en).socialCover.src, enFigures[1].src);
    assert.equal(enFigures[1].height, zhFigures[1].height);
    assert.ok(existsSync(new URL("../scripts/illustrations/eastern-zhou-kingship/generate.py", import.meta.url)));
  });

  it("quotes the classical sources verbatim in the Chinese version", () => {
    for (const quote of [
      "君子不欲多上人，况敢陵天子乎！",
      "王章也。未有代德而有二王，亦叔父之所恶也",
      "天王狩于河阳",
      "以臣召君，不可以训。",
      "劫天子，恶名也，而未必利也。",
      "裂其地不足以肥国，得其众不足以劲兵。虽无攻之，名为弑君",
      "徒以名分尚存故也",
      "大国恶有天子，小国利之。",
      "我有敝甲，欲以观中国之政，请王室尊吾号。",
      "王不加位，我自尊耳",
      "我万乘之国也，中山千乘之国也，何侔名于我",
      "无其实，敢处其名乎",
      "乘夏车，称夏王，朝为天子，天下皆从",
      "上觐于天子之庙，而退与诸侯齿长于会同",
      "天子不忘其有勋，使其老策赏仲父，诸侯皆贺",
      "欲以并周室，为天子",
      "犹枝叶相持，莫得居其虚位，海内无主三十余年",
      "今名号不更，无以称成功，传后世。",
    ]) assert.ok(zh.includes(quote), quote);
  });

  it("presents disputed dates and later legends as such", () => {
    assert.match(zh, /\| 魏 \| 前344年或前334年 \|/);
    assert.match(en, /\| Wei \| 344 or 334 BCE \|/);
    assert.match(zh, /称王与朝见孰先孰后，现有材料定不下来/);
    assert.match(zh, /《东周列国志》，早期注释里只有欠债/);
    assert.equal(707 - 256, 451);
    assert.match(zh, /四百五十一年/);
    assert.match(en, /another 451 years/);
  });

  it("keeps prose, captions, and alternative text free of dashes, semicolons, and filler", () => {
    for (const text of [en, zh]) {
      for (const part of [prose(text), ...captions(text), ...alts(text)]) assert.doesNotMatch(part, /[—–‑;；-]/);
    }
    const english = [prose(en), ...captions(en), ...alts(en)].join("\n").toLowerCase();
    assert.doesNotMatch(english, /\b(delv\w*|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|in this digital age|at the end of the day|outside the box|conclusion:|in short|mental model|worth noting|what's important|levers?|key takeaways?|actually|nowhere near|pretty much|fine|noticeably|a lot|tl;dr|short version|bottom line)\b/);
    assert.doesNotMatch([prose(zh), ...captions(zh), ...alts(zh)].join("\n"), /你这个问题|你的这个观察|你的观察|其实非常复杂|很能说明问题|真正的问题在于|不仅是|更是|从某种意义上|值得注意的是|最值得注意|让我们把时间|历史告诉我们|简而言之|总结：|结论：|综上所述|总而言之|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|不是.{1,12}而是|既不是.{1,12}也不是/);
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /\bAI\b|截图|聊天记录|原始对话|提问者|screenshot|chat log/i);
  });
});
