import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "cao-cao-red-cliffs-and-the-south-bank";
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
const figureNames = ["control", "routes", "choices"];

describe("History Talks: Cao Cao, Jiangling, and Red Cliffs", () => {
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
    assert.equal(links(en).length, 12);
  });

  it("ships three outlined bilingual figures in the same places, with the share cover among them", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/chibi-south-bank\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.deepEqual(enFigures.map(f => f[0]), figureNames);
    assert.deepEqual(zhFigures.map(f => f[0]), figureNames);
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.doesNotMatch(svg, /<text/);
    }
    for (const text of [en, zh]) {
      assert.equal((text.match(/<figcaption>/g) ?? []).length, 3);
      for (const caption of text.matchAll(/<figcaption>([^<]+)<\/figcaption>/g)) assert.doesNotMatch(caption[1], /[—–;；]|-/);
    }
    // Each figure follows the same section in both languages.
    const sectionOfFigure = (text: string) => body(text).split(/\n## /).map(section => (section.match(/<figure>/g) ?? []).length);
    assert.deepEqual(sectionOfFigure(en), sectionOfFigure(zh));
    const cover = metadata(en).socialCover;
    assert.equal(cover.src, enFigures[0][3]);
    assert.ok(existsSync(new URL("../scripts/illustrations/chibi-south-bank/generate.py", import.meta.url)));
  });

  it("quotes the Records of the Three Kingdoms and Pei Songzhi verbatim in the Chinese version", () => {
    for (const quote of [
      "且将军大势可以拒操者，长江也。今操得荆州，奄有其地。刘表治水军，蒙冲斗舰，乃以千数，操悉浮以沿江，兼有步兵，水陆俱下。此为长江之险，已与我共之矣。",
      "明公昔破袁氏，今收汉南，威名远著，军势既大，若乘旧楚之饶，以飨吏士，抚安百姓，使安土乐业，则可不劳众而江东稽服矣。",
      "于时韩、马之徒尚狼顾关右，魏武不得安坐郢都以威怀吴会，亦已明矣。彼荆州者，孙、刘之所必争也。",
      "今北土既未平安，加马超、韩遂尚在关西，为操后患。且舍鞍马，仗舟楫，与吴越争衡，本非中国所长。",
      "斜趋汉津，适与羽船会，得济沔，遇表长子江夏太守琦众万余人，与俱到夏口",
      "辟为掾，使招纳长沙、零陵、桂阳",
      "公至赤壁，与备战，不利。于是大疫，吏士多死者，乃引军还",
      "魏武尽得荆州之地，分南郡以北立襄阳郡",
    ]) assert.ok(zh.includes(quote), quote);
    // The "shared barrier" speech is in the main text of Zhou Yu's biography; the Comprehensive Mirror names Zhang Zhao.
    assert.match(zh, /这段话出自《周瑜传》正文/);
    assert.match(zh, /长史张昭等/);
  });

  it("keeps narrative prose free of dashes, semicolons, and filler", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑;；]|--|-/);
    assert.doesNotMatch(prose(en).toLowerCase(), /\b(delve|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game changing|robust|landscape|paradigm|ecosystem|journey|roadmap|in this digital age|at the end of the day|outside the box|conclusion:|in short|mental model|worth noting|what's important|lever|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot|tl;dr|short version|bottom line)\b/);
    assert.doesNotMatch(prose(zh), /你这个问题|你的观察|其实非常复杂|很能说明问题|真正的问题在于|不仅是|更是|从某种意义上|值得注意的是|最值得注意|让我们把时间|历史告诉我们|简而言之|总结：|结论：|综上所述|总而言之|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|不是.{1,12}而是|既不是.{1,12}也不是/);
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /\bAI\b|截图|聊天记录|提问者|screenshot|chat log/i);
  });
});
