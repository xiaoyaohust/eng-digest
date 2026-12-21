import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const english = read("../src/content/system-design/email-system.md");
const chinese = read("../src/content/translations/system-design/email-system.md");
const metadata = (text: string) => parse(text.match(/^---\n([\s\S]*?)\n---/)![1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const fences = (text: string) => [...body(text).matchAll(/^```(\w*)$/gm)].map(match => match[1]);
const outline = (text: string) => body(text).split("\n").flatMap(line => {
  const heading = line.match(/^(#{2,3}) /);
  if (heading) return [heading[1]];
  if (/^```\w/.test(line)) return [line];
  if (/^<div class="table-scroll"/.test(line)) return ["table"];
  const figure = line.match(/email-system\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
  if (figure) return [`figure:${figure[1]}:${figure[2]}x${figure[3]}`];
  return [];
});
const figures = (text: string, lang: "en" | "zh") =>
  [...text.matchAll(new RegExp(`/images/system-design/email-system/([a-z-]+)-${lang}\\.svg`, "g"))].map(match => match[1]);
const pngSize = (path: string) => {
  const bytes = readFileSync(new URL(path, import.meta.url));
  assert.equal(bytes.subarray(1, 4).toString("ascii"), "PNG");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
};

describe("bilingual email system design publication", () => {
  it("publishes the English article and its Chinese translation with share images", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Email System Design/);
    assert.equal(en.topic, "Collaboration & Scheduling");
    assert.equal(String(en.date), "2026-12-20");
    assert.equal(en.draft, false);
    assert.deepEqual(en.level, ["staff", "principal"]);
    assert.match(zh.title, /^邮件系统设计/);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    assert.doesNotMatch(english, /[\u3400-\u9fff]/);
    for (const [image, file] of [[en.socialImage, "email-system.png"], [zh.socialImage, "email-system.zh-CN.png"]]) {
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      assert.deepEqual(pngSize(`../public/social/${file}`), [1200, 630]);
    }
  });

  it("keeps sections, tables, code, and figure placement aligned across languages", () => {
    assert.deepEqual(outline(chinese), outline(english));
    assert.deepEqual(fences(chinese), fences(english));
    for (let number = 1; number <= 18; number++) {
      assert.match(english, new RegExp(`^## ${number}\\. `, "m"));
      assert.match(chinese, new RegExp(`^## ${number}\\. `, "m"));
    }
    const order = ["architecture", "mailbox-storage", "delivery-flows", "sync-and-search", "reliability"];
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
        const path = `../public/images/system-design/email-system/${name}-${lang}.svg`;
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
    const deliveries = 1e9 * 40;
    assert.equal(Math.round(deliveries / 86400 / 1000), 463);
    assert.equal(Math.round(15e9 / 86400 / 1000), 174);
    assert.equal(Math.round(2.5e9 / 86400 / 1000), 29);
    assert.equal(Math.round(20e9 / 86400 / 1000), 231);
    assert.equal(Math.round(14.6 * 1.3 * 3 / 2), 28);
    assert.equal(Math.round((82 + 380) * 1.4), 647);
    assert.equal(1e6 * 3 + 0.6e6, 3.6e6);
    assert.equal(1e6 * 5 + 0.6e6 * 4, 7.4e6);
    assert.equal(Math.round(7.4e6 / 6300), 1175);
    assert.equal(150e6 / 200_000, 750);
    for (const phrase of ["463K/s", "roughly 650 PB", "≈ 28 PB", "6,300 new shards", "about 1,200 row writes/s", "750 Gateway nodes"])
      assert.ok(english.includes(phrase), phrase);
  });

  it("states the inbound durability boundary and the modseq contract", () => {
    for (const phrase of ["Only then do we reply `250 OK`", "reply `451`, not `5xx`", "claim-check pattern",
      "`min_modseq`", "`version_type = external`", "`index.gc_deletes`", "7-day grace period"])
      assert.ok(english.includes(phrase), phrase);
    for (const phrase of ["之后才回复 `250 OK`", "要回 `451` 而不是 `5xx`", "claim-check 模式", "`min_modseq`",
      "`version_type = external`", "`index.gc_deletes`", "7 天宽限期"])
      assert.ok(chinese.includes(phrase), phrase);
  });
});
