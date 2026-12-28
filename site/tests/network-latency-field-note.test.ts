import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "where-network-latency-comes-from";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const editions = [
  { code: "en", title: "Where Network Latency Comes From", card: `${slug}.png`,
    source: read(`../src/content/field-notes/${slug}.md`) },
  { code: "zh", title: "网络延迟到底来自哪里", card: `${slug}.zh-CN.png`,
    source: read(`../src/content/translations/field-notes/${slug}.md`) },
];
const frontmatter = (source: string) => parse(source.split("---")[1]);
const body = (source: string) => source.replace(/^---\n[\s\S]*?\n---\n/, "");
const contentOrder = (source: string) => body(source).trim().split(/\n\s*\n/).map(block => {
  if (block.startsWith("## ")) return "heading";
  if (block.startsWith("<figure")) return block.match(/network-latency\/([a-z]+)-(en|zh)\.svg/)?.[1];
  if (block.startsWith("|")) return block.split("\n").map(row => row.split("|").length);
  if (block.startsWith("```")) return block;
  if (block.startsWith("- [")) return block.split("\n").length;
  return "prose";
});
const links = (source: string) => [...body(source).matchAll(/\]\(([^)]+)\)/g)]
  .map(([, url]) => url.replace(/^\/zh\//, "/"));

describe("Network latency field note", () => {
  it("publishes unnumbered titles in the existing networking topic", () => {
    const [original, translation] = editions.map(({ source, title }) => {
      const data = frontmatter(source);
      assert.equal(data.title, title);
      assert.equal(data.draft, false);
      return data;
    });
    const retries = frontmatter(read("../src/content/field-notes/retries.md"));
    assert.equal(original.topic, "Computer Networking Fundamentals");
    assert.equal(original.topic, retries.topic);
    assert.equal(translation.lang, "zh-CN");
  });

  it("keeps sections, figures, tables, code, and citations aligned", () => {
    const [en, zh] = editions.map(({ source }) => source);
    assert.deepEqual(contentOrder(en), contentOrder(zh));
    assert.deepEqual(links(en), links(zh));
    assert.equal((en.match(/^- \[/gm) ?? []).length, 11);
    for (const note of ["connection-pools", "keep-alive-reuse-probes-and-timeouts", "rpc-rest-and-grpc", "timeouts", "retries"]) {
      assert.ok(links(en).includes(`/field-notes/${note}/`));
    }
    for (const { source } of editions) {
      const slowProbabilities = [10, 50, 100].map(n => `${((1 - 0.99 ** n) * 100).toFixed(1)}%`);
      for (const value of [`${8 + 80 + 80 + 40 + 6 + 40} / ${254 + 160 + 1} ms`,
        `${40 + 6 + 40} / ${86 + 1} ms`, ...slowProbabilities]) {
        assert.ok(body(source).includes(value), value);
      }
    }
  });

  it("ships localized outlined figures and 1200 by 630 PNG cards", () => {
    for (const { code, source, card } of editions) {
      const figures = [...source.matchAll(/<img src="(\/images\/field-notes\/network-latency\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.deepEqual(figures.map(([, , name]) => name), ["waterfall", "queues", "host", "fanout"]);
      for (const [, src, , language, width, height] of figures) {
        assert.equal(language, code);
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text\b/);
        if (src.includes("/fanout-")) {
          const bars = [...svg.matchAll(/<rect x="126" y="\d+" width="([\d.]+)" height="27"/g)].map(([, size]) => Number(size));
          const shares = [1, 10, 50, 100].map(n => 1 - 0.99 ** n);
          assert.equal(bars.length, 2 * shares.length);
          shares.forEach((share, i) => assert.ok(Math.abs(bars[2 * i + 1] / bars[2 * i] - share) < 0.001));
        }
      }
      const social = frontmatter(source).socialImage;
      assert.equal(social.src, `/social/${card}`);
      assert.deepEqual([social.width, social.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${social.src}`, import.meta.url));
      assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });

  it("keeps text free of dash punctuation, semicolons, and stock phrases", () => {
    for (const { source } of editions) {
      const data = frontmatter(source);
      const altTexts = [...source.matchAll(/<img [^>]+ alt="([^"]+)"/g)].map(([, alt]) => alt);
      const prose = body(source)
        .replace(/<style>[\s\S]*?<\/style>/g, "")
        .replace(/```[\s\S]*?```/g, "")
        .replace(/`[^`]*`/g, "")
        .replace(/\]\([^)]*\)/g, "]")
        .replace(/<[^>]+>/g, "")
        .replace(/^\|[ |:-]+\|$/gm, "")
        .replace(/^- /gm, "");
      const text = [prose, data.title, data.description, data.socialImage.alt, ...altTexts].join("\n");
      assert.doesNotMatch(text, /[—–‑；;]|--| - /);
      assert.doesNotMatch(text, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|nowhere near|pretty much|fine|noticeably|a lot|unblock\w*|low hanging fruit|key takeaway|tl;dr|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bnot about\b/i);
      assert.doesNotMatch(text, /简而言之|总而言之|综上所述|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
      assert.doesNotMatch(text, /[?？](?:\s|$)/);
    }
  });
});
