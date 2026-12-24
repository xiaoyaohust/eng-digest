import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "long-polling";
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

describe("Long Polling field note", () => {
  it("joins the networking topic as the newest note with untitled numbering in both languages", () => {
    const data = metadata(en);
    assert.equal(data.title, "Long Polling in Production");
    assert.equal(metadata(zh).title, "Long Polling 的生产实践");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.topic, "Computer Networking Fundamentals");
    assert.equal(data.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    const entries = ["websocket", "server-sent-events", slug].map(id => {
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
    for (const link of ["/field-notes/websocket/", "/field-notes/server-sent-events/", "/field-notes/keep-alive-reuse-probes-and-timeouts/", "/field-notes/ports-sockets-connections-and-capacity/"]) assert.ok(links(en).includes(link));
    const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
    assert.deepEqual(code(en), code(zh));
    assert.equal((en.match(/class="table-scroll"/g) ?? []).length, 5);
    assert.equal((en.split("## Further Reading\n")[1].match(/^- \[/gm) ?? []).length, 11);
    assert.equal((zh.split("## 延伸阅读\n")[1].match(/^- \[/gm) ?? []).length, 11);
    assert.ok(prose(en).split(/\s+/).length >= 6000);
    assert.ok((zh.match(/[\u3400-\u9fff]/g) ?? []).length >= 10000);
  });

  it("states protocol facts, dated developments, and arithmetic that match the sources", () => {
    for (const text of ["April 2011", "`Cache-Control: no-store`", "`410 Gone`", "200 request threads", "one sixteenth",
      "20 seconds", "`X-Consul-Index`", "`fetch.max.wait.ms`", "at most 24 hours", "`proxy_next_upstream`", "125 seconds",
      "June 2024", "June 2021", "September 2023", "March 2025", "June 2025", "October 2026", "June 2023", "March 2026", "November 2026"])
      assert.ok(en.includes(text), text);
    const clients = 100_000, eventRate = 1 / 60, hold = 25;
    assert.deepEqual([1, 5, hold].map(seconds => clients / seconds), [100_000, 20_000, 4_000]);
    assert.deepEqual([1, 5, hold].map(seconds => Number((clients / seconds * 1_200 / 1e6).toFixed(1))), [120, 24, 4.8]);
    const averagePoll = (1 - Math.exp(-eventRate * hold)) / eventRate;
    assert.equal(averagePoll.toFixed(1), "20.4");
    assert.equal(Math.round(clients / averagePoll / 100) * 100, 4_900);
    assert.equal(Math.round((1 - Math.exp(-eventRate * hold)) * 100), 34);
    const gap = 0.09 / (averagePoll + 0.09);
    assert.equal((gap * 100).toFixed(2), "0.44");
    assert.equal(Math.round(clients * eventRate * gap * 86_400 / 10_000) * 10_000, 630_000);
    assert.equal(Math.round(clients / 15 / 100) * 100, 6_700);
    assert.equal(200 / hold, 8);
    assert.equal((clients * 20 * 1024 / 2 ** 30).toFixed(1), "1.9");
    assert.equal(clients / 0.2, 500_000);
    assert.equal(clients * 0.125, 12_500);
    assert.equal(400_000 / 12_500, 32);
    assert.deepEqual([86_400, 86_400 / 20], [86_400, 4_320]);
    for (const value of ["4,900", "34 percent", "0.44 percent", "630,000", "6,700", "1.9 GiB", "500,000", "12,500", "32 seconds", "4,320"])
      assert.ok(en.includes(value), value);
  });

  it("ships five bilingual outlined SVG figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/field-notes\/long-polling\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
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
    for (const [text, file] of [[en, "long-polling.png"], [zh, "long-polling.zh-CN.png"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/long-polling/${script}`, import.meta.url)), script);
  });

  it("keeps narrative prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
