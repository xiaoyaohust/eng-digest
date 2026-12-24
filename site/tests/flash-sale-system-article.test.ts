import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const english = read("../src/content/system-design/flash-sale-system.md");
const chinese = read("../src/content/translations/system-design/flash-sale-system.md");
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
  const figure = line.match(/flash-sale-system\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
  if (figure) return [`figure:${figure[1]}:${figure[2]}x${figure[3]}`];
  return line.trim() && !line.trim().startsWith("<") ? ["paragraph"] : [];
});
const figures = (text: string, lang: "en" | "zh") =>
  [...text.matchAll(new RegExp(`/images/system-design/flash-sale-system/([a-z-]+)-${lang}\\.svg`, "g"))].map(match => match[1]);
const pngSize = (path: string) => {
  const bytes = readFileSync(new URL(path, import.meta.url));
  assert.equal(bytes.subarray(1, 4).toString("ascii"), "PNG");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
};

describe("bilingual flash sale design publication", () => {
  it("publishes the English article and its Chinese translation with share images", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Flash Sale System Design/);
    assert.equal(en.topic, "Real-Time Systems");
    assert.equal(en.draft, false);
    assert.deepEqual(en.level, ["staff", "principal"]);
    assert.match(zh.title, /^秒杀系统设计/);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    assert.doesNotMatch(english, /[\u3400-\u9fff]/);
    for (const [image, file] of [[en.socialImage, "flash-sale-system.png"], [zh.socialImage, "flash-sale-system.zh-CN.png"]]) {
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      assert.deepEqual(pngSize(`../public/social/${file}`), [1200, 630]);
    }
  });

  it("keeps sections, paragraphs, tables, code, and figure placement aligned across languages", () => {
    assert.deepEqual(outline(chinese), outline(english));
    assert.deepEqual(codeBlocks(chinese), codeBlocks(english));
    for (let number = 1; number <= 15; number++) {
      assert.match(english, new RegExp(`^## ${number}\\. `, "m"));
      assert.match(chinese, new RegExp(`^## ${number}\\. `, "m"));
    }
    const order = ["traffic-funnel", "architecture", "redis-gate", "payment-race", "waiting-room"];
    // Each figure appears twice per page: the full-size link and the image.
    assert.deepEqual(figures(english, "en").filter((_, i) => i % 2), order);
    assert.deepEqual(figures(chinese, "zh").filter((_, i) => i % 2), order);
    assert.deepEqual(figures(english, "zh"), []);
    assert.deepEqual(figures(chinese, "en"), []);
    assert.deepEqual([...english.matchAll(/Figure (\d)\./g)].map(m => m[1]), ["1", "2", "3", "4", "5"]);
    assert.deepEqual([...chinese.matchAll(/图 (\d)\./g)].map(m => m[1]), ["1", "2", "3", "4", "5"]);
  });

  it("ships well-formed, accessible SVG figures whose sizes match the article", () => {
    for (const [name, size] of outline(english).filter(item => item.startsWith("figure:")).map(item => item.split(":").slice(1))) {
      const [width, height] = size.split("x");
      for (const lang of ["en", "zh"]) {
        const path = `../public/images/system-design/flash-sale-system/${name}-${lang}.svg`;
        assert.ok(existsSync(new URL(path, import.meta.url)), path);
        const svg = read(path);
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
    assert.equal(5e6 * 2 / 10, 1e6);
    assert.equal(Math.round(1e6 / 60 / 1000), 17);
    assert.equal(Math.round((1 - 17_000 / 1e6) * 100), 98);
    assert.equal(200 / 0.02 / 2, 5000);
    assert.equal(40_000 / 5000, 8);
    assert.equal(50_000 * 300, 15e6);
    assert.equal(1e6 * 2 * 100, 200e6);
    assert.equal(50_000 * 3, 150_000);
    assert.equal(1e6 / 20_000 * 2, 100);
    assert.equal(10_000 * 0.1, 1000);
    assert.equal(10_000 / 2.5e6, 0.004);
    assert.equal(5e6 / 10, 500_000);
    assert.equal(Math.round(10 / 0.015 / 100) * 100, 700);
    assert.equal(Math.round(1e6 * 0.7 / 300 / 100) / 10, 2.3);
    assert.equal(300_000 / 60, 5000);
    for (const phrase of ["17K orders/s on average", "~14,500 orders/s", "~120,000 calls/s", "8 primaries", "150K QPS",
      "about 1,000 units", "0.004 per second", "about 2.3K per second"])
      assert.ok(english.includes(phrase), phrase);
  });

  it("states the correctness contract in both languages", () => {
    for (const phrase of ["`available + reserved + sold = total`", "FOR UPDATE OF i", "FOR UPDATE SKIP LOCKED", "`acks=all`",
      "CHECK (available + reserved + sold = total)", "`SET NX`", "`READ COMMITTED`", "`give_back = 0`", "`give_back = 1`",
      "`SET gate = available`", "redis.call('HSET', KEYS[3], ARGV[1], 'R')", "Idempotency-Key: 7f3c..."]) {
      assert.ok(english.includes(phrase), phrase);
      assert.ok(chinese.includes(phrase), phrase);
    }
    for (const phrase of ["Redis rejects quickly, and PostgreSQL decides who bought", "A 202 is not a purchase"])
      assert.ok(english.includes(phrase), phrase);
    for (const phrase of ["Redis 负责快速拒绝，PostgreSQL 负责判定谁买到", "202 不等于买到"])
      assert.ok(chinese.includes(phrase), phrase);
  });
});
