import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "heat-map";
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
  const figure = line.match(/heat-map\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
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
const order = ["architecture", "spatial-rollup", "hot-cell", "query-planner", "rendering", "correction-sharding"];

describe("bilingual Heat Map system design publication", () => {
  it("joins the existing Streaming & Analytics group with share images in both languages", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Heat Map System Design/);
    assert.equal(en.topic, metadata(read("../src/content/system-design/high-throughput-user-event-pipeline.md")).topic);
    assert.equal(en.draft, false);
    assert.match(zh.title, /^Heat Map 系统设计/);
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

  it("keeps the capacity, tile, and query arithmetic consistent", () => {
    const near = (actual: number, stated: number, tolerance = 0.05) => assert.ok(Math.abs(actual / stated - 1) <= tolerance, `${actual} vs ${stated}`);
    const rate = 1e10 / 86_400;
    near(rate, 116e3);
    near(rate * 5, 600e3);
    near(600e3 * 100, 60e6);
    near(600e3 / 100, 6e3);
    near(1e10 * 30, 300e9);
    near(300e9 * 365, 110e12);
    assert.deepEqual([20e3 * 10 * 0.2, 20e3 * 20 * 0.2].map(Math.round), [40e3, 80e3]);
    assert.deepEqual([20e3 * 10 * 0.05, 20e3 * 20 * 0.05].map(Math.round), [10e3, 20e3]);
    near(rate * 3600, 417e6);
    near(100e3 / 64, 1600);
    assert.deepEqual([300 * 12, 300 * 288, 500 * 60, 500 * 1440], [3600, 86_400, 30_000, 720_000]);
    assert.equal(7 ** 2, 49);
    assert.equal([0, 1, 2, 3, 4, 5].reduce((sum, z) => sum + 4 ** z, 0), 1365);
    near(544 * 16, 9000);
    // 10:07 to 12:43 stitched from 3 + 10 + 1 + 8 + 3 buckets.
    assert.equal(3 * 1 + 10 * 5 + 1 * 60 + 8 * 5 + 3 * 1, 12 * 60 + 43 - (10 * 60 + 7));
    assert.equal(3 + 10 + 1 + 8 + 3, 25);
    const n = 2 ** 12, lon = (x: number) => (x / n) * 360 - 180;
    const lat = (y: number) => (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
    assert.deepEqual([lon(656), lat(1584), lon(657), lat(1583)].map(v => v.toFixed(3)), ["-122.344", "37.719", "-122.256", "37.788"]);
    const geometry = JSON.parse(read(`../scripts/illustrations/${slug}/geometry.json`));
    assert.deepEqual([geometry.tile.id, geometry.tile.count, geometry.family.count], ["12/656/1583", 544, 49]);
    for (const figure of ["116K", "600K", "60 MB/s", "300 GB", "110 TB", "20K QPS", "99.99%", "500 ms", "~2,150 m²", "~29 m", "~0.105 km²", "~200 m", "~5.16 km²", "~1.4 km",
      "~253 km²", "~9.9 km", "3,600", "86,400", "30,000", "720,000", "12,938", "8,192", "1,365", "544", "-122.344, 37.719, -122.256, 37.788"])
      for (const text of [english, chinese]) assert.ok(text.includes(figure), figure);
  });

  it("keeps all four rollup levels, seven bottlenecks, and twelve failure modes", () => {
    const rows = (text: string, name: string) => text.split(`aria-label="${name}"`)[1].split("</div>")[0].split("\n").filter(line => line.startsWith("| ")).length - 2;
    for (const [en, zh, count] of [["Rollup levels", "汇总层级", 4], ["Bottleneck summary", "瓶颈汇总", 7], ["Failure modes", "故障模式", 12], ["Rendering options", "渲染方案对比", 6]] as const)
      assert.deepEqual([rows(english, en), rows(chinese, zh)], [count, count], en);
  });

  it("keeps every table, query, and API contract in both languages", () => {
    for (const text of [english, chinese]) {
      assert.match(text, /^CREATE TABLE heatmap_l1$/m);
      for (const phrase of ["(spatial cell, time bucket) -> aggregate", "ENGINE = SummingMergeTree", "PARTITION BY toDate(bucket_start)", "POST /v1/heatmap/events",
        "GET /v1/heatmap/tiles/{z}/{x}/{y}", "GET /v1/heatmap/hotspots", "POST /v1/heatmap/exports", "`422 QUERY_TOO_EXPENSIVE`", "ORDER BY c DESC", "LIMIT 20;",
        "heatmap:{tenant}:{metric}:{segment}:{z}:{x}:{y}:{time_window}:{dataset_version}", "key = (cell_id, salt), salt in 0..63", "<= 2,000", "<= 20,000",
        "h3ToParent(cell_id, 7)", "REPLACE PARTITION '2026-08-20' FROM heatmap_l1_staging;", "SUM(count) = 103", "`(H3 parent r4, virtual shard salt)`", "`stale-if-error`"])
        assert.ok(text.includes(phrase), phrase);
    }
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
    assert.doesNotMatch(prose(english), /\b(?:delv\w*|tapestry|leverag\w*|really|truly|unlock\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game.chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|tl;dr|bottom line|key takeaway|in short|in summary|interview\w*|navigat\w*|promot\w*|levers?)\b/i);
    assert.doesNotMatch(prose(chinese), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态|范式|旅程|路线图|归根结底|值得注意|面试|追问|利用|提升|关键在于/);
  });
});
