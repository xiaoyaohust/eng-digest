import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicId, fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const slug = "browsers-and-mobile-apps";
const en = read(`../src/content/field-notes/${slug}.md`);
const zh = read(`../src/content/translations/field-notes/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const codeBlocks = (text: string) => text.match(/```[\s\S]*?```/g);
const prose = (text: string) => body(text)
  .replace(/<style>[\s\S]*?<\/style>/g, "")
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const blockTypes = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
  const heading = block.match(/^#{2,3} /);
  if (heading) return heading[0].trim();
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "region";
  if (block.startsWith("|")) return block.split("\n").map(row => row.split("|").length).join(",");
  if (block.startsWith("```")) return block.split("\n")[0];
  if (block.startsWith("- ")) return `reading:${block.split("\n").length}`;
  return block.startsWith("**") ? "lead" : "paragraph";
});

describe("Browser and mobile app field note", () => {
  it("opens the web request topic with unnumbered titles in both languages", () => {
    const primary = metadata(en);
    const translated = metadata(zh);
    assert.equal(primary.title, "Browsers and Mobile Apps as System Clients");
    assert.equal(translated.title, "浏览器与移动 App：系统中的客户端");
    for (const title of [primary.title, translated.title])
      assert.doesNotMatch(title, /\d|chapter|part|第.{1,3}[章篇节]/i);
    assert.equal(primary.topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicName(primary.topic, "en"), primary.topic);
    assert.equal(fieldNoteTopicName(primary.topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(fieldNoteTopicId(primary.topic), "field-topic-what-happens-during-a-web-request");
    assert.equal(fieldNoteTopicName("A topic without a translation", "zh-CN"), "A topic without a translation");
    assert.equal(translated.lang, "zh-CN");
    assert.deepEqual([primary.draft, translated.draft], [false, false]);
  });

  it("aligns headings, paragraphs, figures, table cells, code, and links across languages", () => {
    assert.deepEqual(blockTypes(en), blockTypes(zh));
    assert.deepEqual(codeBlocks(en), codeBlocks(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)]
      .map(match => match[1].replace(/^\/zh\//, "/"));
    assert.deepEqual(links(en).sort(), links(zh).sort());
    assert.equal(links(zh).length, [...zh.matchAll(/\]\((?:https:|\/zh\/)/g)].length);
    assert.equal((en.match(/^- \[/gm) ?? []).length, 12);
    assert.equal((en.match(/class="table-scroll client-table"/g) ?? []).length, 4);
  });

  it("keeps the worked examples consistent with their inputs", () => {
    const cold = 260 + 80 * 4 + 40;
    const warm = 80 + 40;
    assert.deepEqual([cold, warm], [620, 120]);
    assert.deepEqual([cold, warm].map(ms => Math.round(ms * 60 / 1000)), [37, 7]);
    assert.deepEqual([60, 120].map(hz => Math.round(100 * hz / 1000)), [6, 12]);
    const tail = 1.06 * 11.6;
    assert.equal(tail.toFixed(1), "12.3");
    assert.equal((60 * tail / 54_000 * 100).toFixed(1), "1.4");
    assert.equal(Math.round(4 * tail), 49);
    assert.equal((0.99 ** 7 * 100).toFixed(1), "93.2");
    assert.equal(Math.round(2_000_000 / 300), 6_667);
    assert.equal(50 * 12 * 8 / 2_000, 2.4);
    assert.equal(50 * 0.4 * 8 / 2_000, 0.08);
    for (const text of [en, zh])
      for (const value of ["620", "120", "37", "1.4", "49 J", "240 ms", "93%|93 percent", "6{,}667", "2.4", "0.08", "11.6", "54,000 J"])
        assert.ok(value.split("|").some(option => body(text).includes(option)), value);
  });

  it("ships four pairs of outlined vector figures and two PNG share cards", () => {
    for (const [text, lang, pngName] of [[en, "en", `${slug}.png`], [zh, "zh", `${slug}.zh-CN.png`]]) {
      const figures = [...text.matchAll(/<img src="(\/images\/field-notes\/browsers-and-mobile-apps\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.deepEqual(figures.map(([, , name]) => name),
        ["request-to-render", "cache-and-outbox", "radio-and-lifecycle", "client-boundary"]);
      for (const [, src, , figureLang, width, height] of figures) {
        assert.equal(figureLang, lang);
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text\b/);
      }
      const card = metadata(text).socialImage;
      assert.equal(card.src, `/social/${pngName}`);
      assert.deepEqual([card.width, card.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${card.src}`, import.meta.url));
      assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });

  it("keeps narration, alt text, and captions free of dash punctuation and stock phrases", () => {
    for (const text of [en, zh]) {
      const { title, description, socialImage } = metadata(text);
      const figureAlts = [...text.matchAll(/<img [^>]+ alt="([^"]+)"/g)].map(match => match[1]);
      const visible = [prose(text), title, description, socialImage.alt, ...figureAlts].join("\n");
      assert.doesNotMatch(visible, /[—–‑；;]|--| - /);
      assert.doesNotMatch(visible, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|nowhere near|pretty much|fine|noticeably|a lot|unblock\w*|low hanging fruit|key takeaway|tl;dr|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bisn['’]t about\b|\bnot about\b/i);
      assert.doesNotMatch(visible, /简而言之|总而言之|综上所述|值得注意的是|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
      assert.doesNotMatch(visible, /[?？]/);
    }
  });
});
