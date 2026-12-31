import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicId, fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const slug = "caches-in-production";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const editions = [
  { source: read(`../src/content/field-notes/${slug}.md`), lang: "en", title: "Caches in Production", card: `${slug}.png` },
  { source: read(`../src/content/translations/field-notes/${slug}.md`), lang: "zh", title: "缓存的生产实践", card: `${slug}.zh-CN.png` },
];
const metadata = (source: string) => parse(source.split("---")[1]);
const body = (source: string) => source.replace(/^---\n[\s\S]*?\n---\n/, "");
const codeBlocks = (source: string) => body(source).match(/```[\s\S]*?```/g);
const blockTypes = (source: string) => body(source).trim().split(/\n\s*\n/).map(block => {
  const heading = block.match(/^#{2,3} /);
  if (heading) return heading[0].trim();
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "table region";
  if (block.startsWith("<table")) return block.split("<tr ").slice(1).map(row => (row.match(/<t[dh] /g) ?? []).length).join(",");
  if (block.startsWith("```")) return block.split("\n")[0];
  if (block.startsWith("- ")) return `reading:${block.split("\n").length}`;
  if (block.startsWith("<style>")) return "style";
  return "paragraph";
});
const figures = (source: string) => [...source.matchAll(/<img src="(\/images\/field-notes\/caches-in-production\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)".*? alt="([^"]+)"/g)];
const prose = (source: string) => body(source)
  .replace(/<style>[\s\S]*?<\/style>/g, "")
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^- /gm, "");

describe("Caches in Production field note", () => {
  it("reuses the bilingual web request topic with unnumbered titles", () => {
    const topic = metadata(editions[0].source).topic;
    assert.equal(topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicName(topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(fieldNoteTopicId(topic), "field-topic-what-happens-during-a-web-request");
    assert.equal(metadata(editions[1].source).lang, "zh-CN");
    for (const { source, title } of editions) {
      assert.equal(metadata(source).title, title);
      assert.doesNotMatch(title, /\d|\bchapter\b|\bpart\b|第.{1,3}[章篇节]/i);
      assert.equal(metadata(source).draft, false);
    }
  });

  it("keeps sections, paragraphs, figures, table, equations, numbers, and references aligned", () => {
    const [en, zh] = editions.map(edition => edition.source);
    assert.deepEqual(blockTypes(en), blockTypes(zh));
    assert.deepEqual(codeBlocks(en), codeBlocks(zh));
    const links = (source: string) => [...body(source).matchAll(/\]\(([^)]+)\)/g)].map(([, url]) => url);
    const translated = links(zh);
    assert.ok(translated.every(url => url.startsWith("https://") || url.startsWith("/zh/field-notes/")));
    assert.deepEqual(links(en), translated.map(url => url.replace(/^\/zh\//, "/")));
    const crossLinks = links(en).filter(url => url.startsWith("/field-notes/"));
    assert.equal(new Set(crossLinks).size, 9);
    assert.equal((en.match(/^- \[/gm) ?? []).length, 10);
    assert.equal((en.match(/class="table-scroll cache-table"/g) ?? []).length, 1);
    assert.equal((en.match(/scope="row"/g) ?? []).length, 4);
    const readRate = 50_000;
    const originBudget = 2_000;
    assert.deepEqual([95, 80, 0].map(hit => readRate * (100 - hit) / 100), [2_500, 10_000, 50_000]);
    assert.equal(100 * (1 - originBudget / readRate), 96);
    assert.equal((100 - 80) * (100 - 90) / 100, 2);
    assert.equal(5 + 30, 35);
    for (const source of [en, zh])
      for (const value of ["50,000", "2,000", "95%", "2,500", "80%", "10,000", "96%", "1,000", "999", "90%", "2%", "35"])
        assert.ok(body(source).includes(value), value);
  });

  it("ships four dimensioned SVGs with outlined text and a full-size PNG per language", () => {
    for (const { source, lang, card } of editions) {
      const images = figures(source);
      assert.deepEqual(images.map(([, , name]) => name), ["read-path", "write-paths", "stale-refill", "hot-key"]);
      for (const [, src, , figureLang, width, height] of images) {
        assert.equal(figureLang, lang);
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text\b/);
      }
      const og = metadata(source).socialImage;
      assert.equal(og.src, `/social/${card}`);
      assert.deepEqual([og.width, og.height], [1200, 627]);
      const png = readFileSync(new URL(`../public${og.src}`, import.meta.url));
      assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 627]);
    }
  });

  it("keeps both editions free of dash punctuation, banned phrases, and rhetorical questions", () => {
    for (const { source } of editions) {
      const { title, description, socialImage } = metadata(source);
      const alts = figures(source).map(([, , , , , , alt]) => alt);
      const visible = [title, description, socialImage.alt, ...alts, prose(source)].join("\n");
      assert.doesNotMatch(visible, /[—–‑；;?？]|--| - /);
      assert.doesNotMatch(visible, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|nowhere near|pretty much|fine|noticeably|a lot|unblock\w*|low hanging fruit|key takeaway|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bisn['’]t about\b|\bnot about\b/i);
      assert.doesNotMatch(visible, /简而言之|总而言之|综上所述|值得注意的是|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
    }
  });
});
