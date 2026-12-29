import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicId, fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const slug = "web-and-application-servers";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const english = read(`../src/content/field-notes/${slug}.md`);
const chinese = read(`../src/content/translations/field-notes/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "").trim();

const outline = (text: string) => body(text).split(/\n\s*\n/).map(block => {
  if (block.startsWith("## ")) return "heading";
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "table region";
  if (block.startsWith("|")) return `table of ${block.split("\n").length} rows`;
  if (block.startsWith("- ")) return `list of ${block.split("\n").length} items`;
  return "paragraph";
});

const links = (text: string) => [...body(text).matchAll(/\]\(([^)]+)\)/g)]
  .map(([, href]) => href.replace(/^\/zh\//, "/"));
const prose = (text: string) => body(text)
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");

describe("Web servers and application servers field note", () => {
  it("publishes both unnumbered titles under the existing bilingual topic", () => {
    const primary = metadata(english);
    const translation = metadata(chinese);
    assert.equal(primary.title, "Web Servers and Application Servers in Production");
    assert.equal(translation.title, "Web 服务器与应用服务器的生产实践");
    assert.equal(primary.topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicId(primary.topic), "field-topic-what-happens-during-a-web-request");
    assert.equal(fieldNoteTopicName(primary.topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(translation.lang, "zh-CN");
    assert.equal(primary.draft, false);
    assert.equal(translation.draft, false);
  });

  it("keeps the translation aligned in structure, examples, and sources", () => {
    assert.deepEqual(outline(english), outline(chinese));
    assert.deepEqual(links(english), links(chinese));
    const technicalTerms = (text: string) => [...body(text).matchAll(/`([^`]+)`/g)].map(([, term]) => term);
    assert.deepEqual(technicalTerms(english), technicalTerms(chinese));
    for (const [text, reading] of [[english, "Further Reading"], [chinese, "延伸阅读"]]) {
      assert.match(body(text), /3\.02/);
      assert.match(body(text), /1\.32/);
      assert.match(body(text), /4\.1%/);
      for (const amount of ["10,000", "39 MiB", "9.77 GiB", "4.88 GiB", "78 MiB", "500 MiB", "15.6 GiB"]) {
        assert.ok(body(text).includes(amount), amount);
      }
      assert.equal((body(text).split(`## ${reading}\n`)[1].match(/^- \[/gm) ?? []).length, 12);
      assert.equal((text.match(/class="table-scroll"/g) ?? []).length, 2);
    }
    for (const related of ["browsers-and-mobile-apps", "load-balancers", "api-gateways", "content-delivery-networks",
      "connection-pools", "timeouts", "retries", "where-network-latency-comes-from"]) {
      assert.ok(links(english).includes(`/field-notes/${related}/`), related);
    }
  });

  it("ships matched, accessible SVGs with outlined text", () => {
    const figures = (text: string, locale: string) =>
      [...text.matchAll(/<img src="(\/images\/[^"]+-(en|zh)\.svg)" width="(\d+)" height="(\d+)"[^>]* alt="([^"]+)"/g)]
        .map(([, src, suffix, width, height]) => {
          assert.equal(suffix, locale);
          const svg = read(`../public${src}`);
          assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
          assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
          assert.match(svg, /<use href="#g/);
          assert.doesNotMatch(svg, /<text/);
          return src.split("/").at(-1)?.replace(`-${locale}.svg`, "");
        });
    const expected = ["request-path", "concurrency", "upstream", "drain"];
    assert.deepEqual(figures(english, "en"), expected);
    assert.deepEqual(figures(chinese, "zh"), expected);
    for (const text of [english, chinese]) {
      assert.deepEqual([...text.matchAll(/<figcaption>\S+ (\d)\./g)].map(([, number]) => number), ["1", "2", "3", "4"]);
    }
  });

  it("ships bilingual PNG share cards at 1200 by 630", () => {
    for (const [text, suffix] of [[english, ""], [chinese, ".zh-CN"]]) {
      const { src, alt, width, height } = metadata(text).socialImage;
      assert.equal(src, `/social/${slug}${suffix}.png`);
      assert.ok(alt);
      assert.deepEqual([width, height], [1200, 630]);
      const png = readFileSync(new URL(`../public${src}`, import.meta.url));
      assert.equal(png.subarray(1, 4).toString("ascii"), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [width, height]);
    }
  });

  it("keeps prose free of dash punctuation, banned phrases, and posed questions", () => {
    for (const text of [english, chinese]) assert.doesNotMatch(prose(text), /[—–‑?？;；]|--| - /);
    assert.doesNotMatch(prose(english), /\w-\w/);
    assert.doesNotMatch(prose(english), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revoluti[oz]\w*|ground.breaking|game.chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|nowhere near|pretty much|fine|a lot|levers?|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(english), /\bisn['’]t about\b|\bnot about\b|, not\b/i);
    assert.doesNotMatch(prose(chinese), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
