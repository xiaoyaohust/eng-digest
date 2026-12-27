import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const enDir = "../src/content/field-notes/";
const zhDir = "../src/content/translations/field-notes/";
const en = read(`${enDir}retries.md`);
const zh = read(`${zhDir}retries.md`);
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
  if (block.startsWith("## ")) return "heading";
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "region";
  if (block.startsWith("|")) return block.split("\n").map(row => row.split("|").length).join(",");
  if (block.startsWith("```")) return block.split("\n")[0];
  if (block.startsWith("- ")) return `reading:${block.split("\n").length}`;
  return "paragraph";
});

describe("Retries field note", () => {
  it("joins an existing topic and publishes both unnumbered titles", () => {
    const primary = metadata(en);
    const translated = metadata(zh);
    assert.equal(primary.title, "Retries in Production");
    assert.equal(translated.title, "重试机制的生产实践");
    const topics = new Set(readdirSync(new URL(enDir, import.meta.url))
      .filter(file => file !== "retries.md" && file.endsWith(".md"))
      .map(file => metadata(read(enDir + file)).topic));
    assert.ok(topics.has(primary.topic));
    assert.equal(primary.topic, metadata(read(enDir + "timeouts.md")).topic);
    assert.equal(translated.lang, "zh-CN");
    assert.equal(primary.draft, false);
    assert.equal(translated.draft, false);
  });

  it("aligns prose blocks, figures, table cells, code, and sources across languages", () => {
    assert.deepEqual(blockTypes(en), blockTypes(zh));
    assert.deepEqual(codeBlocks(en), codeBlocks(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)]
      .map(match => match[1].replace(/^\/zh\//, "/"));
    assert.deepEqual(links(en), links(zh));
    assert.ok(en.includes("](/field-notes/timeouts/)"));
    assert.ok(zh.includes("](/zh/field-notes/timeouts/)"));
    assert.equal((en.match(/^- \[/gm) ?? []).length, 11);
    assert.equal((en.match(/class="table-scroll retry-table"/g) ?? []).length, 3);
  });

  it("keeps the reported probability, amplification, deadline, and budget examples consistent", () => {
    const probabilities = [1, 2, 3].map(attempts => (1 - 0.01 ** attempts) ** 103 * 100);
    const values = probabilities.map((value, i) => value.toFixed([1, 2, 4][i]) + "%");
    values.push(
      (1 + 0.01 + 0.01 ** 2).toFixed(4),
      `4³ = ${4 ** 3}`,
      (100 * 4 ** 3).toLocaleString("en-US"),
      String(450 - 30 - 180 - 65),
      String(850 + 850 * 0.1),
    );
    for (const value of values)
      for (const text of [en, zh]) assert.ok(body(text).includes(value), value);
  });

  it("ships four pairs of outlined vector figures and two PNG share cards", () => {
    for (const [text, lang, pngName] of [[en, "en", "retries.png"], [zh, "zh", "retries.zh-CN.png"]]) {
      const figures = [...text.matchAll(/<img src="(\/images\/field-notes\/retries\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.deepEqual(figures.map(([, , name]) => name), ["amplification", "idempotency", "jitter", "recovery"]);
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

  it("keeps the narration and captions free of dash punctuation, semicolons, and stock phrases", () => {
    for (const text of [en, zh]) {
      const { title, description, socialImage } = metadata(text);
      const figureAlts = [...text.matchAll(/<img [^>]+ alt="([^"]+)"/g)].map(match => match[1]);
      const visible = [prose(text), title, description, socialImage.alt, ...figureAlts].join("\n");
      assert.doesNotMatch(visible, /[—–‑；;]|--| - /);
      assert.doesNotMatch(visible, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|nowhere near|pretty much|fine|noticeably|a lot|unblock\w*|low hanging fruit|key takeaway|tl;dr|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bisn['’]t about\b|\bnot about\b/i);
      assert.doesNotMatch(visible, /简而言之|总而言之|综上所述|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
      assert.doesNotMatch(visible, /[?？](?:\s|$)/);
    }
  });
});
