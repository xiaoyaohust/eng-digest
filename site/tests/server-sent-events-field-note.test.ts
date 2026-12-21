import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "server-sent-events";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/field-notes/${slug}.md`);
const zh = read(`../src/content/translations/field-notes/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop code, inline code, link targets, markup, table rules, and list markers.
const prose = (text: string) => body(text)
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "")
  .replaceAll("Server-Sent Events", "")
  .replaceAll("UTF-8", "");

describe("Server-Sent Events field note", () => {
  it("joins the networking topic as the newest note with untitled numbering in both languages", () => {
    const data = metadata(en);
    assert.equal(data.title, "Server-Sent Events in Production");
    assert.equal(metadata(zh).title, "Server-Sent Events 的生产实践");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.topic, "Computer Networking Fundamentals");
    assert.equal(data.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    const entries = ["websocket", slug].map(id => {
      const item = metadata(read(`../src/content/field-notes/${id}.md`));
      return { id, data: { ...item, date: new Date(item.date) } };
    });
    assert.equal(newestFirst(entries)[0].id, slug);
    assert.equal(groupByLatestArticle(entries, entry => entry.data.topic)[0][0], data.topic);
  });

  it("keeps the two languages aligned block by block with the same links, code, and tables", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("### ")) return "subheading";
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("<div") || block.startsWith("</div")) return "region";
      if (block.startsWith("|")) return `table:${block.split("\n").length}`;
      if (block.startsWith("```")) return `code:${block.split("\n")[0]}`;
      if (block.startsWith("- ")) return `list:${block.split("\n").length}`;
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    for (const link of ["/field-notes/websocket/", "/field-notes/http-versions-https-and-tls/"]) assert.ok(links(en).includes(link));
    const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
    assert.deepEqual(code(en), code(zh));
    assert.equal((en.match(/class="table-scroll"/g) ?? []).length, 3);
    assert.equal((en.split("## Further Reading\n")[1].match(/^- \[/gm) ?? []).length, 10);
    assert.equal((zh.split("## 延伸阅读\n")[1].match(/^- \[/gm) ?? []).length, 10);
    assert.ok(prose(en).split(/\s+/).length >= 6000);
    assert.ok((zh.match(/[\u3400-\u9fff]/g) ?? []).length >= 10000);
  });

  it("states protocol facts, dated developments, and arithmetic that match the sources", () => {
    for (const text of ["`Last-Event-ID`", "`retry`", "204 No Content", "65,535", "`SETTINGS_MAX_CONCURRENT_STREAMS`",
      "`X-Accel-Buffering: no`", "15 seconds", "125 seconds", "rolling 55 second window", "June 2022", "May 2021",
      "April 2023", "July 2025", "January 2021", "October 2016", "November 2022", "`2025-03-26`", "13 to 30 minutes"])
      assert.ok(en.includes(text), text);
    assert.equal(Math.round(50_000 / 2), 25_000);
    assert.equal(Math.floor(65_535 / 400), 163);
    assert.equal((65_536 / 15_000).toFixed(1), "4.4");
    assert.equal(Math.round(200_000 / 3), 66_667);
    assert.equal(200_000 * 40 * 400, 3.2e9);
    assert.equal(200 * 600 * 500, 60e6);
    assert.equal(5_000 * 5 * 600 * 500, 7.5e9);
    assert.equal((1e6 * 30 * 1024 / 2 ** 30).toFixed(1), "28.6");
    assert.equal(8 + 9 + 22 + 52, 91);
    assert.equal("id: 8812:1042\nevent: log\ndata: \n\n".length, 33);
    assert.equal("Compiling module storage (14 of 40)".length, 35);
    for (const value of ["25,000", "163 events", "4.4 seconds", "66,700", "3.2 GB", "60 MB", "7.5 GB", "28.6 GiB", "33 bytes"])
      assert.ok(en.includes(value), value);
  });

  it("ships five bilingual outlined SVG figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/field-notes\/server-sent-events\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.equal(enFigures.length, 5);
    assert.deepEqual(enFigures.map(f => f.slice(0, 3)), zhFigures.map(f => f.slice(0, 3)));
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
      assert.doesNotMatch(svg, /<text/);
    }
    for (const [text, prefix] of [[en, "Figure"], [zh, "图"]] as const)
      assert.deepEqual([...text.matchAll(/<figcaption>(\S+) (\d)/g)].map(match => `${match[1]}${match[2]}`), [1, 2, 3, 4, 5].map(n => `${prefix}${n}`));
    for (const [text, file] of [[en, "server-sent-events.png"], [zh, "server-sent-events.zh-CN.png"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/server-sent-events/${script}`, import.meta.url)), script);
  });

  it("keeps narrative prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
