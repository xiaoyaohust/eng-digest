import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "online-llm-inference-serving";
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
  const figure = line.match(/online-llm-inference-serving\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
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
const order = ["architecture", "generation", "dataflow", "fencing", "failures", "admission"];

describe("bilingual LLM inference serving publication", () => {
  it("stays in the existing AI Platforms & Security group with share images in both languages", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^LLM Inference Serving System Design/);
    assert.equal(en.topic, metadata(read("../src/content/system-design/streaming-ai-chat-platform.md")).topic);
    assert.equal(en.draft, false);
    assert.match(zh.title, /^LLM Inference Serving 系统设计/);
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
    // Markdown does not close bold when ** sits between punctuation and a letter.
    for (const line of prose(chinese).split("\n")) line.split("**").forEach((part, i, parts) => {
      if (i % 2) assert.ok(!/[。：，）]$/.test(part) || !/^[^\s。，：；、）]/.test(parts[i + 1]), line);
    });
  });

  it("ships well-formed, accessible SVG figures whose sizes match the article", () => {
    for (const [name, size] of outline(english).filter(item => item.startsWith("figure:")).map(item => item.split(":").slice(1))) {
      const [width, height] = size.split("x");
      for (const lang of ["en", "zh"]) {
        const svg = read(`../public/images/system-design/${slug}/${name}-${lang}.svg`);
        assert.match(svg, new RegExp(`^<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img"`));
        assert.match(svg, /<title id="title">[^<]+<\/title>/);
        assert.match(svg, /<desc id="description">[^<]+<\/desc>/);
        assert.match(svg, /<\/svg>\n$/);
        assert.doesNotMatch(svg, /&(?!amp;|lt;|gt;|quot;|#x?[0-9a-f]+;)/i);
        if (lang === "en") assert.doesNotMatch(svg, /[\u3400-\u9fff]/);
        else assert.match(svg, /[\u3400-\u9fff]/);
      }
    }
  });

  it("keeps the token, fleet, and KV memory arithmetic consistent", () => {
    const rps = 100_000, prompt = 500, output = 150, prefillRate = 10_000, decodeRate = 2_000;
    assert.equal(rps * prompt, 50e6);
    assert.equal(rps * output, 15e6);
    assert.equal((rps * prompt) / prefillRate, 5_000);
    assert.equal((rps * output) / decodeRate, 7_500);
    const serial = 1 / (prompt / prefillRate + output / decodeRate);
    assert.ok(Math.abs(serial - 8) < 1e-9);
    assert.ok(Math.abs(decodeRate / output - 13.3) < 0.05);
    for (const [groups, headroom] of [[7_500, 9_750], [rps / 10, 13_000], [rps / 8, 16_250]]) assert.equal(Math.round(groups * 1.3), headroom);
    assert.equal(2_000 / prefillRate, 0.2);
    const token = 2 * 32 * 8 * 128 * 2, MiB = 2 ** 20, GiB = 2 ** 30;
    assert.equal(token, 128 * 1024);
    assert.equal((2_512 * token) / MiB, 314);
    assert.equal(Math.floor((50 * GiB) / (2_512 * token)), 163);
    assert.equal(((24_000 * token) / GiB).toFixed(1), "2.9");
    assert.equal(Math.floor((50 * GiB) / (24_000 * token)), 17);
    assert.equal(rps * 3, 300_000);
    assert.equal((rps * 3 / 10_000) * (output / 3), 1_500);
    assert.equal((rps * 1_000 * 86_400) / 1e12, 8.64);
    assert.equal(Array.from({ length: 100 }, (_, i) => 500 + i).reduce((a, b) => a + b), 54_950);
    for (const figure of ["50M/s", "15M/s", "7,500", "9,750", "10,000", "13,000", "12,500", "16,250", "13.3", "200 ms", "128 KiB", "314 MiB", "163", "2.9 GiB", "300,000", "600 MB", "8.64 TB", "54,950", "599"])
      for (const text of [english, chinese]) assert.ok(text.includes(figure), figure);
  });

  it("keeps every API, state, and failure contract in both languages", () => {
    for (const text of [english, chinese])
      for (const phrase of ["service InferenceService", "`idempotency_key`", "`request_id`", "`attempt_id`", "`output_offset`", "`deadline_unix_ms`", "`max_new_tokens`", "`max_output_tokens`",
        "RequestContext {", "idem:{tenantId}:{idempotencyKey}", "IN_PROGRESS | COMPLETED | FAILED | UNKNOWN_EXECUTION", "PREFILL_QUEUED -> PREFILL_RUNNING -> DECODE_ACTIVE",
        "`require_durable_execution = true`", "`REPLAY_UNAVAILABLE`", "`Last-Event-ID`", "`409 Conflict`", "RESOURCE_EXHAUSTED or UNAVAILABLE", "| A. ", "| B. ", "| C. ", "| D. "])
        assert.ok(text.includes(phrase), phrase);
  });

  it("keeps unbreakable inline code short enough for phones outside scroll regions", () => {
    for (const text of [english, chinese]) {
      const flowing = body(text).replace(/```[\s\S]*?```/g, "").replace(/<div class="table-scroll"[\s\S]*?<\/div>/g, "");
      for (const [, code] of flowing.matchAll(/`([^`]+)`/g))
        for (const token of code.split(/\s+/)) assert.ok(token.length <= 36, token);
    }
  });

  it("keeps narrative prose free of dashes, interview scaffolding, and stock phrases", () => {
    for (const text of [english, chinese]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(english), /\b(?:delv\w*|tapestry|leverag\w*|really|truly|unlock\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game.chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|tl;dr|bottom line|key takeaway|in short|in summary|interview\w*)\b/i);
    assert.doesNotMatch(prose(chinese), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态|范式|旅程|路线图|归根结底|值得注意|面试|追问/);
  });
});
