import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "flash-sale-notify-me";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const english = read(`../src/content/system-design/${slug}.md`);
const chinese = read(`../src/content/translations/system-design/${slug}.md`);
const metadata = (text: string) => parse(text.match(/^---\n([\s\S]*?)\n---/)![1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const codeBlocks = (text: string) => [...body(text).matchAll(/^```(\w*)\n([\s\S]*?)^```$/gm)].map(match => [match[1], match[2]]);
// Every structural line in order: headings, code fences, tables with their
// column and row counts, list items, and figures.
const outline = (text: string) => body(text).replace(/^```(\w*)\n[\s\S]*?^```$/gm, "```$1").split("\n").flatMap(line => {
  const heading = line.match(/^(#{2,3}) /);
  if (heading) return [heading[1]];
  if (/^```\w/.test(line)) return [line];
  if (/^\|/.test(line)) return [`row:${line.split("|").length}`];
  if (/^- /.test(line)) return ["bullet"];
  if (/^\d+\. /.test(line)) return [`step:${line.split(".")[0]}`];
  const figure = line.match(/flash-sale-notify-me\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
  if (figure) return [`figure:${figure[1]}:${figure[2]}x${figure[3]}`];
  return line.trim() && !line.trim().startsWith("<") ? ["paragraph"] : [];
});
const figures = (text: string, lang: "en" | "zh") =>
  [...text.matchAll(new RegExp(`<img src="/images/system-design/${slug}/([a-z-]+)-${lang}\\.svg"`, "g"))].map(match => match[1]);
// Narrative prose only: drop code, inline code, link targets, markup, table rules, and list markers.
const prose = (text: string) => body(text)
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const order = ["architecture", "send-timeline", "subscribe-handshake", "reliable-delivery", "reschedule", "restock-waves"];

describe("bilingual flash sale Notify Me design publication", () => {
  it("joins the existing Real-Time Systems group with share images in both languages", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Flash Sale Notify Me System Design/);
    assert.equal(en.topic, metadata(read("../src/content/system-design/flash-sale-system.md")).topic);
    assert.equal(en.draft, false);
    assert.match(zh.title, /^秒杀开售提醒（Notify Me）系统设计/);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    assert.doesNotMatch(english, /[\u3400-\u9fff]/);
    for (const [image, file] of [[en.socialImage, `${slug}.png`], [zh.socialImage, `${slug}.zh-CN.png`]]) {
      assert.equal(image.src, `/social/${file}`);
      const bytes = readFileSync(new URL(`../public/social/${file}`, import.meta.url));
      assert.equal(bytes.subarray(1, 4).toString("ascii"), "PNG");
      assert.deepEqual([image.width, image.height], [1200, 630]);
      assert.deepEqual([bytes.readUInt32BE(16), bytes.readUInt32BE(20)], [1200, 630]);
    }
  });

  it("keeps sections, paragraphs, tables, code, and figures aligned across languages", () => {
    assert.deepEqual(outline(chinese), outline(english));
    assert.deepEqual(codeBlocks(chinese), codeBlocks(english));
    assert.deepEqual(figures(english, "en"), order);
    assert.deepEqual(figures(chinese, "zh"), order);
    assert.deepEqual([...english.matchAll(/Figure (\d)\./g)].map(m => m[1]), ["1", "2", "3", "4", "5", "6"]);
    assert.deepEqual([...chinese.matchAll(/图 (\d)\./g)].map(m => m[1]), ["1", "2", "3", "4", "5", "6"]);
    for (const text of [english, chinese]) assert.doesNotMatch(body(text), /^#{2,3} \d/m);
  });

  it("ships well-formed, accessible SVG figures whose sizes match the article", () => {
    for (const [name, size] of outline(english).filter(item => item.startsWith("figure:")).map(item => item.split(":").slice(1))) {
      const [width, height] = size.split("x");
      for (const lang of ["en", "zh"]) {
        const svg = read(`../public/images/system-design/${slug}/${name}-${lang}.svg`);
        assert.match(svg, new RegExp(`^<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img"`));
        assert.match(svg, /<title id="title">[^<]+<\/title>/);
        assert.match(svg, /<desc id="desc">[^<]+<\/desc>/);
        assert.match(svg, /<\/svg>\n$/);
        assert.doesNotMatch(svg, /&(?!amp;|lt;|gt;|quot;|#x?[0-9a-f]+;)/i);
        if (lang === "en") assert.doesNotMatch(svg, /[\u3400-\u9fff]/);
        else assert.match(svg, /[\u3400-\u9fff]/);
      }
    }
  });

  it("keeps the capacity arithmetic consistent", () => {
    const minutes = (count: number, perSecond: number) => Math.round(count / perSecond / 6) / 10;
    assert.equal(1000 * 10_000 + 10e6, 20e6);
    assert.equal(8e6 * 1.25, 10e6);
    assert.equal(Math.round(5e6 / 600 / 100) / 10, 8.3);
    assert.equal(15e6 / 600, 25_000);
    assert.equal(minutes(5e6, 9000), 9.3);
    assert.equal(minutes(3e6, 1000), 50);
    assert.equal(Math.round(minutes(200_000, 100)), 33);
    assert.deepEqual([3 + 1.2 * 9.3, 30 + 1.2 * 50, 10 + 1.2 * 33].map(Math.round), [14, 90, 50]);
    assert.equal(20e6 * 200 * 30 / 1e9, 120);
    assert.equal(8e6 / 100, 80_000);
    assert.equal(Math.round(8e6 / (9.3 * 60) * 2 / 1000), 29);
    assert.equal(8e6 + 3e6 + 200_000, 11.2e6);
    assert.equal(Math.round(11.2 * 2 * 0.625), 14);
    assert.equal(1000 * 3 * 256, 768_000);
    assert.equal(256 * 1000, 256_000);
    assert.equal(18_000 * 0.1, 1800);
    assert.equal(30 * 300, 9000);
  });

  it("states the delivery contract in both languages", () => {
    for (const phrase of ["`expected_version = 0`", "FOR UPDATE SKIP LOCKED", "attribute_not_exists(job_user)", "`UNKNOWN`", "`EXPIRED`",
      "source_version < 7", "`only_if_sent_in`", "`emit_limit = 1000`", "`NOTIFIED`", "devices.d1.token = :failed_token", "`SET NX`",
      "DEFAULT '-infinity'", "`apns-collapse-id`"])
      for (const text of [english, chinese]) assert.ok(text.includes(phrase), phrase);
  });

  it("keeps narrative prose free of dashes and stock phrases", () => {
    for (const text of [english, chinese]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(english), /\b(?:delv\w*|tapestry|leverag\w*|really|truly|unlock\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game.chang\w*|robust\w*|landscapes?|paradigms?|journeys?|actually|significantly|clearly|noticeably|a lot|tl;dr|bottom line|key takeaway|in short|in summary)\b/i);
    assert.doesNotMatch(prose(chinese), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|范式|旅程|路线图/);
  });
});
