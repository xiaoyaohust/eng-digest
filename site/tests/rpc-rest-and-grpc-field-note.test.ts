import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "rpc-rest-and-grpc";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/field-notes/${slug}.md`);
const zh = read(`../src/content/translations/field-notes/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop code, inline code, link targets, markup, table rules, and list markers.
const prose = (text: string) => body(text)
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "")
  .replaceAll("Server-Sent Events", "")
  .replaceAll("Trailers-Only", "")
  .replaceAll("Network-based", "");

describe("RPC, REST, and gRPC field note", () => {
  it("joins the networking topic as the newest note with untitled numbering in both languages", () => {
    const data = metadata(en);
    assert.equal(data.title, "RPC, REST, and gRPC in Production");
    assert.equal(metadata(zh).title, "RPC、REST 与 gRPC 的生产实践");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.topic, "Computer Networking Fundamentals");
    assert.equal(data.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    const entries = ["websocket", "server-sent-events", "long-polling", slug].map(id => {
      const item = metadata(read(`../src/content/field-notes/${id}.md`));
      return { id, data: { ...item, date: new Date(item.date) } };
    });
    assert.equal(newestFirst(entries)[0].id, slug);
    assert.equal(groupByLatestArticle(entries, entry => entry.data.topic)[0][0], data.topic);
  });

  it("keeps the two languages aligned block by block with the same links, code, and tables", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("### ")) return "subheading";
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure")) return "figure";
      if (block.startsWith("<div") || block.startsWith("</div")) return "region";
      if (block.startsWith("|")) return `table:${block.split("\n").length}`;
      if (block.startsWith("```")) return `code:${block.split("\n")[0]}`;
      if (block.startsWith("- ")) return `list:${block.split("\n").length}`;
      return "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    for (const link of ["/field-notes/websocket/", "/field-notes/server-sent-events/", "/field-notes/long-polling/", "/field-notes/keep-alive-reuse-probes-and-timeouts/", "/field-notes/http-versions-https-and-tls/"]) assert.ok(links(en).includes(link));
    const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
    assert.deepEqual(code(en), code(zh));
    assert.equal((en.match(/class="table-scroll"/g) ?? []).length, 7);
    assert.equal((en.split("## Further Reading\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.equal((zh.split("## 延伸阅读\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.ok(prose(en).split(/\s+/).length >= 8000);
    assert.ok((zh.match(/[\u3400-\u9fff]/g) ?? []).length >= 10000);
  });

  it("states protocol facts, dated developments, and arithmetic that match the sources", () => {
    for (const text of ["January 1976", "at Sun in 1994", "at Xerox PARC in 1984", "17 codes", "`grpc-timeout`", "`pick_first`",
      "`MAX_CONNECTION_AGE`", "`DEADLINE_EXCEEDED` is 4", "`UNAVAILABLE` is 14", "65,535 bytes", "at least 24 hours", "over 4 MB by default",
      "RFC 10008, June 2026", "Internet Draft, November 2026", "CNCF sandbox since 2024", "December 2026", "6.25 percent", "1.77 percent"])
      assert.ok(en.includes(text), text);
    assert.equal(200 * 0.5, 100);
    const uncertain = Math.round(50 * 0.001 * 86_400);
    assert.deepEqual([uncertain, uncertain / 2], [4_320, 2_160]);
    assert.deepEqual([40_000 * 5_000 / 1e6, 30 / 60], [200, 0.5]);
    assert.equal((65_535 / 0.04 / 1e6).toFixed(1), "1.6");
    assert.deepEqual([0.02, 0.2].map(seconds => Math.round(100 / seconds)), [5_000, 500]);
    assert.deepEqual([50, 120, 80].map((spent => own => spent -= own)(800)), [750, 630, 550]);
    assert.deepEqual([3 ** 3, 3 ** 5], [27, 243]);
    assert.deepEqual([300 * 100, 600 / 300], [30_000, 2]);
    assert.equal((0.999 ** 4 * 100).toFixed(1), "99.6");
    assert.ok(3 * 70 > 200 && 0.3 / 40 < 0.01);
    for (const value of ["100 ms waiting", "4,320", "2,160", "200 MB", "1.6 MB", "5,000 calls", "750 ms", "630 ms", "550 ms", "27 calls", "243 times", "30,000", "99.6 percent"])
      assert.ok(en.includes(value), value);
  });

  it("encodes the example messages to the bytes and sizes printed in the article", () => {
    const varint = (value: number): number[] => value < 128 ? [value] : [(value & 127) | 128, ...varint(value >>> 7)];
    const field = (number: number, value: number | string) => typeof value === "number"
      ? [(number << 3) | 0, ...varint(value)]
      : [(number << 3) | 2, ...varint(Buffer.byteLength(value)), ...Buffer.from(value)];
    const quote = (destination: string) => [field(1, 1042), field(2, destination), field(3, 1200), field(4, 1)];
    const json = (destination: string) => JSON.stringify({ order_id: 1042, destination, weight_grams: 1200, express: true }).length;
    const printed = en.match(/```text\n(08 92 08[\s\S]*?)```/)![1].trim().split("\n").map(line => line.split(/\s{3,}/)[0]);
    assert.deepEqual(quote("Oakland").map(bytes => Buffer.from(bytes).toString("hex").replace(/..(?=.)/g, "$& ")), printed);
    assert.deepEqual([quote("Oakland").flat().length, json("Oakland")], [17, 76]);
    assert.deepEqual([quote("x".repeat(1_000)).flat().length, json("x".repeat(1_000))], [1_011, 1_069]);
    const reply = { order_id: 1042, carrier: "ACME", price_cents: 1899, eta_days: 2 };
    assert.deepEqual([Object.values(reply).flatMap((value, index) => field(index + 1, value)).length, JSON.stringify(reply).length], [14, 66]);
    for (const text of [en, zh])
      for (const value of ["17", "76", "1,011", "1,069", "2.2 MB"]) assert.ok(text.includes(value), value);
    assert.equal((20_000 * ((76 - 17) + (66 - 14)) / 1e6).toFixed(1), "2.2");
  });

  it("ships five bilingual outlined SVG figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/field-notes\/rpc-rest-and-grpc\/([a-z0-9-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.equal(enFigures.length, 5);
    assert.deepEqual(enFigures.map(f => f.slice(0, 3)), zhFigures.map(f => f.slice(0, 3)));
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
      assert.doesNotMatch(svg, /<text/);
    }
    for (const [text, prefix] of [[en, "Figure"], [zh, "图"]] as const)
      assert.deepEqual([...text.matchAll(/<figcaption>(\S+) (\d)/g)].map(match => `${match[1]}${match[2]}`), [1, 2, 3, 4, 5].map(n => `${prefix}${n}`));
    for (const [text, file] of [[en, "rpc-rest-and-grpc.png"], [zh, "rpc-rest-and-grpc.zh-CN.png"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/rpc-rest-and-grpc/${script}`, import.meta.url)), script);
  });

  it("keeps narrative prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
