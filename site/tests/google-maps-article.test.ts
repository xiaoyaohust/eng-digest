import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "google-maps";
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
  const figure = line.match(/google-maps\/([a-z-]+)-(?:en|zh)\.svg" width="(\d+)" height="(\d+)"/);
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
const order = ["capacity", "architecture", "tiles", "routing", "traffic", "navigation"];

describe("bilingual Google Maps system design publication", () => {
  it("joins the existing Real-Time Systems group with share images in both languages", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.match(en.title, /^Google Maps System Design/);
    assert.equal(en.topic, metadata(read("../src/content/system-design/flash-sale-system.md")).topic);
    assert.equal(en.draft, false);
    assert.match(zh.title, /^Google Maps 系统设计/);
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

  it("keeps the capacity, tile, and freshness arithmetic consistent", () => {
    const near = (actual: number, stated: number, tolerance = 0.05) => assert.ok(Math.abs(actual / stated - 1) <= tolerance, `${actual} vs ${stated}`);
    const points = (1e9 * 35 * 60) / 604_800;
    near(points, 3.5e6);
    near(points * 3, 10.5e6);
    near(points / 15, 230e3);
    near((points * 3) / 15, 700e3);
    near(1e9 / 86_400, 12e3);
    near((3 * 1e9) / 86_400, 35e3);
    near(points / 60, 58e3);
    near((points * 3) / 60, 175e3);
    near((3 * 1e11) / 86_400, 3.5e6);
    near(3.5e6 * 25e3, 88e9);
    near(88 * 8, 700);
    near((64e6 * 1000 * 2) / 250, 5e8, 0.03);
    near(3.5e6 * 86_400 * 30, 9e12);
    near((47e3 * 0.02), 950);
    near(10.5e6 / 20e3, 525);
    assert.equal(5e6 * 5, 25e6);
    assert.equal(15 + 5 + 60 + 30 + 15 + 30, 155);
    near(155 / 60, 2.6);
    const n = 2 ** 12, lat = (47.606 * Math.PI) / 180;
    assert.equal(Math.floor(((-122.332 + 180) / 360) * n), 656);
    assert.equal(Math.floor(((1 - Math.asinh(Math.tan(lat)) / Math.PI) / 2) * n), 1430);
    for (const figure of ["100 PB", "88 GB/s", "700 Gbps", "123 GB", "256 GB", "25 MB", "230K/s", "700K/s", "58K/s", "175K/s", "35K/s", "349 ms", "134 ms",
      "4.7 ms", "3,700", "6.7 s", "2.8 s", "2,016", "99.99%", "99.9%", "30%", "80%", "25%", "5,500", "10,000", "350 MB/s", "0.1 ms", "20 ms", "150 ms"])
      for (const text of [english, chinese]) assert.ok(text.includes(figure), figure);
  });

  it("keeps every table, query, and API contract in both languages", () => {
    for (const text of [english, chinese]) {
      for (const table of ["places", "releases", "incidents", "incident_reports", "location_history"]) assert.match(text, new RegExp(`^CREATE TABLE ${table} \\(`, "m"));
      for (const phrase of ["CREATE UNIQUE INDEX releases_one_active", "CREATE UNIQUE INDEX incidents_open", "nav:{session_id}", "GET /v1/map/manifest", "POST /v1/routes",
        "POST /v1/navigation-sessions", "/eta?passed_segments=57", "/reroute", "POST /v1/location-batches", "POST /v1/places/search", "POST /v1/incidents",
        "`404 NO_ROUTE`", "`409 GRAPH_EXPIRED`", "HAVING COUNT(DISTINCT trip_id) >= 3", "SUM(length_m) / SUM(travel_s) * 3.6",
        "(n * observed_kmh + 5 * typical_kmh) / (n + 5)", "forward_min + backward_min >= best_so_far", "\"modifier\": \"log1p\"", "PRIMARY KEY ((user_id, day), ts)"])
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
    assert.doesNotMatch(prose(english), /\b(?:delv\w*|tapestry|leverag\w*|really|truly|unlock\w*|embrac\w*|elevat\w*|revolutioni\w*|groundbreaking|game.chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|tl;dr|bottom line|key takeaway|in short|in summary|interview\w*)\b/i);
    assert.doesNotMatch(prose(chinese), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态|范式|旅程|路线图|归根结底|值得注意|面试|追问/);
  });
});
