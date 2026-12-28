import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const slug = "content-delivery-networks";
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

describe("Content delivery network field note", () => {
  it("joins the web request topic with unnumbered titles in both languages", () => {
    const primary = metadata(en);
    const translated = metadata(zh);
    assert.equal(primary.title, "Content Delivery Networks in Production");
    assert.equal(translated.title, "内容分发网络（CDN）的生产实践");
    for (const title of [primary.title, translated.title])
      assert.doesNotMatch(title, /\d|chapter|part|第.{1,3}[章篇节]/i);
    assert.equal(primary.topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicName(primary.topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(primary.topic, metadata(read("../src/content/field-notes/browsers-and-mobile-apps.md")).topic);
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
    assert.equal((en.match(/class="table-scroll cdn-table"/g) ?? []).length, 5);
  });

  it("keeps the worked examples consistent with their inputs", () => {
    const [direct, edge, origin, work] = [150, 30, 120, 50];
    assert.deepEqual([3 * direct + work, 3 * edge + origin + work, 3 * edge], [500, 260, 90]);
    assert.deepEqual([500 + 2 * direct, 260 + 2 * edge, 90 + 2 * edge], [800, 320, 150]);
    assert.equal(direct + work, edge + origin + work);
    assert.ok(14.6 * (1 + 2 + 4) >= 100 && 14.6 * (1 + 2) < 100);
    assert.equal(100_000 * 100 * 8 / 1e6, 80);
    assert.equal(Math.ceil(80 / (25 * 0.6)), 6);
    const hitRatio = (perHour: number) => perHour / (1 + perHour);
    assert.deepEqual([hitRatio(100), hitRatio(0.5)].map(value => Math.round(value * 100)), [99, 33]);
    const misses = 100 * (1 - hitRatio(0.5));
    assert.equal(Math.round(misses), 67);
    assert.equal(Math.round(misses * (1 - hitRatio(misses))), 1);
    assert.deepEqual([100 / 41, 100 * 40 / 41].map(value => value.toFixed(1)), ["2.4", "97.6"]);
    assert.deepEqual([99, 97, 90].map(percent => 100_000 * (100 - percent) / 100), [1_000, 3_000, 10_000]);
    assert.equal(20_000 * 0.5, 10_000);
    assert.equal(Math.round(100 * (0.95 * 0.99 + 0.05 * 0.6)), 97);
    assert.equal(Math.round(100 * (0.95 * 20 * 0.99 + 0.05 * 10_000 * 0.6) / (0.95 * 20 + 0.05 * 10_000)), 61);
    assert.deepEqual([edge + 3 * origin, direct + 3 * 2, edge + origin, direct + 2], [390, 156, 150, 152]);
    assert.equal(3 ** 4, 81);
    assert.equal(Math.round(20 / (100 - 65.5) * 100), 58);
    assert.deepEqual([10_000, 100_000].map(gigabytes => gigabytes * 0.05), [500, 5_000]);
    assert.equal(512 + 88, 600);
    for (const text of [en, zh])
      for (const value of ["500 ms", "800 ms", "260", "90 ms", "80 Gb/s", "33", "67", "2.4", "10{,}000", "10,000", "390 ms", "156 ms", "152 ms", "81", "58", "61", "5,000"])
        assert.ok(body(text).includes(value), value);
  });

  it("ships four pairs of outlined vector figures and two PNG share cards", () => {
    for (const [text, lang, pngName] of [[en, "en", `${slug}.png`], [zh, "zh", `${slug}.zh-CN.png`]]) {
      const figures = [...text.matchAll(/<img src="(\/images\/field-notes\/content-delivery-networks\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.deepEqual(figures.map(([, , name]) => name),
        ["request-path", "cache-tiers", "stampede-and-load", "edge-and-data"]);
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
