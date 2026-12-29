import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicId, fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read("../src/content/field-notes/api-gateways.md");
const zh = read("../src/content/translations/field-notes/api-gateways.md");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "").trim();
const code = (text: string) => body(text).match(/```[\s\S]*?```/g) ?? [];
const links = (text: string) => [...body(text).matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
const outline = (text: string) => body(text).split(/\n\s*\n/).map(block => {
  if (block.startsWith("### ")) return "subheading";
  if (block.startsWith("## ")) return "heading";
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "table-region";
  if (block.startsWith("|")) return `table:${block.split("\n").length}`;
  if (block.startsWith("```")) return "code";
  if (block.startsWith("- ")) return `list:${block.split("\n").length}`;
  return "paragraph";
});
const prose = (text: string) => body(text)
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "")
  .replace(/Proxy-Wasm|Server-Sent Events|fail-open|fail-closed/g, "");

describe("API gateways field note", () => {
  it("publishes unnumbered bilingual titles in the existing web request topic", () => {
    const primary = metadata(en);
    const translation = metadata(zh);
    assert.equal(primary.title, "API Gateways in Production");
    assert.equal(translation.title, "API 网关的生产实践");
    assert.equal(primary.topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicName(primary.topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(fieldNoteTopicId(primary.topic), "field-topic-what-happens-during-a-web-request");
    assert.equal(translation.lang, "zh-CN");
    assert.equal(primary.draft, false);
    assert.equal(translation.draft, false);
  });

  it("keeps the translation aligned by paragraph, heading, figure, table, code and source", () => {
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(code(en), code(zh));
    assert.deepEqual(links(en), links(zh));
    for (const slug of ["browsers-and-mobile-apps", "where-network-latency-comes-from", "load-balancers",
      "content-delivery-networks", "connection-pools", "timeouts", "retries"]) {
      assert.ok(links(en).includes(`/field-notes/${slug}/`), slug);
    }
    const figures = (text: string, suffix: string) => [...text.matchAll(/<img src="(\/images\/[^"]+-(en|zh)\.svg)" width="(\d+)" height="(\d+)"[^>]* alt="([^"]+)"/g)]
      .map(([, src, lang, width, height]) => {
        assert.equal(lang, suffix);
        const svg = read(`../public${src}`);
        assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text/);
        return [src.replace(`-${lang}.svg`, ""), width, height];
      });
    const englishFigures = figures(en, "en");
    assert.deepEqual(englishFigures, figures(zh, "zh"));
    assert.deepEqual(englishFigures.map(([path]) => path.split("/").pop()), ["edge-stack", "data-control", "auth-quota", "bff-cells"]);
    for (const [text, heading, caption] of [[en, "Further Reading", "Figure"], [zh, "延伸阅读", "图"]]) {
      assert.equal((body(text).split(`## ${heading}\n`)[1].match(/^- \[/gm) ?? []).length, 12);
      assert.deepEqual([...text.matchAll(/<figcaption>\S+ (\d)\./g)].map(match => match[1]), ["1", "2", "3", "4"], caption);
      assert.equal((text.match(/class="table-scroll"/g) ?? []).length, 2);
    }
  });

  it("keeps the latency, quota, buffer, and rollout examples in both versions", () => {
    const examples = [
      ["60 to 120 ms", "60 到 120 毫秒"],
      [`${3 * 60} to ${3 * 120} ms`, `${3 * 60} 到 ${3 * 120} 毫秒`],
      [`${9 * 60} to ${(9 * 120).toLocaleString("en-US")} ms`, `${9 * 60} 到 ${(9 * 120).toLocaleString("en-US")} 毫秒`],
      [`${100 * 0.5} tokens over the next 0.5 seconds`, `0.5 秒补回 ${100 * 0.5} 个令牌`],
      [`${(10 * 100).toLocaleString("en-US")} per second in aggregate`, `合计最多每秒 ${(10 * 100).toLocaleString("en-US")} 个`],
      [`${10 * 20} tokens in outstanding leases`, `未结清的租约最多占用 ${10 * 20} 个令牌`],
      [`${((1 - 0.99 ** 2) * 100).toFixed(2)}%`, `${((1 - 0.99 ** 2) * 100).toFixed(2)}%`],
      [`${Math.round(10_000 * (1 - 0.99 ** 2))} requests per second`, `每秒 ${Math.round(10_000 * (1 - 0.99 ** 2))} 个请求`],
      [`${(2000 * 8 / 1024).toFixed(1)} GiB`, `${(2000 * 8 / 1024).toFixed(1)} GiB`],
      ["5 percent of eligible traffic", "5% 的合格流量"],
    ];
    for (const [english, chinese] of examples) {
      assert.ok(en.includes(english), english);
      assert.ok(zh.includes(chinese), chinese);
    }
  });

  it("ships a 1200 by 630 PNG share card for each language", () => {
    for (const [text, path] of [[en, "/social/api-gateways.png"], [zh, "/social/api-gateways.zh-CN.png"]]) {
      const { src, width, height } = metadata(text).socialImage;
      assert.equal(src, path);
      assert.deepEqual([width, height], [1200, 630]);
      const png = readFileSync(new URL(`../public${src}`, import.meta.url));
      assert.equal(png.subarray(1, 4).toString("ascii"), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [width, height]);
    }
  });

  it("keeps prose free of dash punctuation, banned phrases and rhetorical questions", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑?？;；]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revoluti[oz]\w*|ground.breaking|game.chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|nowhere near|pretty much|fine|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b|, not\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
