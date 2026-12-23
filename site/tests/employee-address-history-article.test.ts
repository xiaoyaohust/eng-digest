import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const english = read("../src/content/system-design/employee-address-history.md");
const chinese = read("../src/content/translations/system-design/employee-address-history.md");
const metadata = (text: string) => parse(text.match(/^---\n([\s\S]*?)\n---/)![1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const codeBlocks = (text: string) => [...body(text).matchAll(/^```(\w*)\n([\s\S]*?)^```$/gm)].map(match => [match[1], match[2]]);
const outline = (text: string) => body(text).split("\n").flatMap(line => {
  const heading = line.match(/^(#{2,3}) /);
  if (heading) return [heading[1]];
  if (/^```\w/.test(line)) return [line];
  if (/^<div class="table-scroll"/.test(line)) return ["table"];
  if (/^\| --- /.test(line)) return [`columns:${line.split("|").length}`];
  const figure = line.match(/employee-address-history\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
  if (figure) return [`figure:${figure[1]}:${figure[2]}x${figure[3]}`];
  return [];
});
const figures = (text: string, lang: "en" | "zh") =>
  [...text.matchAll(new RegExp(`/images/system-design/employee-address-history/([a-z-]+)-${lang}\\.svg`, "g"))].map(match => match[1]);
const pngSize = (path: string) => {
  const bytes = readFileSync(new URL(path, import.meta.url));
  assert.equal(bytes.subarray(1, 4).toString("ascii"), "PNG");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
};

describe("bilingual employee address history design publication", () => {
  it("publishes the English article and its Chinese translation with share images", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Employee Address History System Design/);
    assert.equal(String(en.date), "2026-12-22");
    assert.equal(en.draft, false);
    assert.deepEqual(en.level, ["staff", "principal"]);
    assert.match(zh.title, /^员工地址历史系统设计/);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    assert.doesNotMatch(english, /[\u3400-\u9fff]/);
    for (const [image, file] of [[en.socialImage, "employee-address-history.png"], [zh.socialImage, "employee-address-history.zh-CN.png"]]) {
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      assert.deepEqual(pngSize(`../public/social/${file}`), [1200, 630]);
    }
  });

  it("keeps sections, tables, code, and figure placement aligned across languages", () => {
    assert.deepEqual(outline(chinese), outline(english));
    assert.deepEqual(codeBlocks(chinese), codeBlocks(english));
    for (let number = 1; number <= 15; number++) {
      assert.match(english, new RegExp(`^## ${number}\\. `, "m"));
      assert.match(chinese, new RegExp(`^## ${number}\\. `, "m"));
    }
    const order = ["architecture", "valid-time-lookup", "correction-split", "cache-and-outbox", "bitemporal"];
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
        const path = `../public/images/system-design/employee-address-history/${name}-${lang}.svg`;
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
    assert.equal(10e6 * 10, 100e6);
    assert.equal(5000 * 86400, 432e6);
    assert.equal(50_000 * 0.95, 47_500);
    assert.equal(50_000 * 0.05 * 10 + 47_500, 72_500);
    assert.equal(Math.round(47_500 * 0.5 / 1000), 24);
    assert.equal(Math.round(10_000 / 86400 * 100) / 100, 0.12);
    assert.deepEqual([300 * 100e6 / 1e9, 500 * 100e6 / 1e9], [30, 50]);
    assert.equal(10_000 * 365, 3.65e6);
    assert.deepEqual([10_000 * 365 * 2 / 1e6, 10_000 * 365 * 4 / 1e6].map(Math.round), [7, 15]);
    assert.deepEqual([7.3 * 7, 14.6 * 7].map(Math.round), [51, 102]);
    assert.equal(Math.round(432e6 * 100 / 1e9), 43);
    assert.equal(50_000 / 16, 3125);
    for (const phrase of ["~100M periods", "~432M reads/day", "72.5k result rows/s", "~24 MB/s", "≈ 0.12/s",
      "60–150 GB", "51–102 GB", "≈ 43 GB/day", "about 3,125 reads/s per shard"])
      assert.ok(english.includes(phrase), phrase);
  });

  it("states the temporal contract in both languages", () => {
    for (const phrase of ["`[valid_from, valid_to)`", "EXCLUDE USING gist", "SELECT ... FOR UPDATE", "`If-Match`",
      "addr:timeline:{employee_id}:v{timeline_version}", "`asOfVersion`", "SKIP LOCKED", "`btree_gist`"]) {
      assert.ok(english.includes(phrase), phrase);
      assert.ok(chinese.includes(phrase), phrase);
    }
    for (const phrase of ["The replay check runs before the version check", "never fills gaps outside it", "fail closed"])
      assert.ok(english.includes(phrase), phrase);
    for (const phrase of ["重放检查在版本检查之前执行", "绝不填补范围之外的空洞", "fail closed"])
      assert.ok(chinese.includes(phrase), phrase);
  });
});
