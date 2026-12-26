import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "connection-pools";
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
  .replaceAll("The Great Re-shard", "");

describe("Connection pools field note", () => {
  it("joins the networking topic as the newest note with untitled numbering in both languages", () => {
    const data = metadata(en);
    assert.equal(data.title, "Connection Pools in Production");
    assert.equal(metadata(zh).title, "连接池的生产实践");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.topic, "Computer Networking Fundamentals");
    assert.equal(data.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    const entries = ["rpc-rest-and-grpc", "websocket", "server-sent-events", slug].map(id => {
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
    for (const link of ["/field-notes/ports-sockets-connections-and-capacity/", "/field-notes/tcp-connection-costs/", "/field-notes/rpc-rest-and-grpc/", "/field-notes/keep-alive-reuse-probes-and-timeouts/", "/field-notes/http-versions-https-and-tls/"]) assert.ok(links(en).includes(link));
    const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
    assert.deepEqual(code(en), code(zh));
    assert.equal((en.match(/class="table-scroll"/g) ?? []).length, 11);
    assert.equal((en.split("## Further Reading\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.equal((zh.split("## 延伸阅读\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.ok(prose(en).split(/\s+/).length >= 9000);
    assert.ok((zh.match(/[\u3400-\u9fff]/g) ?? []).length >= 10000);
  });

  it("states product defaults and dated developments that match the sources", () => {
    for (const text of ["`tcp_retries2 = 15`", "924 seconds", "28,232 local ports", "6.1.0", "from 87.1 to 99.92 percent", "error `25006`",
      "PgBouncer 1.21.0, released in October 2023", "Version 1.24.0, from January 2025", "PgBouncer 1.26.2, released on December 15, 2026",
      "PostgreSQL 19, released in November 2026", "November 30, 2025", "between 85,000 and 131,000", "between 237 and 394", "up to 66 percent"])
      assert.ok(en.includes(text), text);
    for (const text of ["`tcp_retries2 = 15`", "924 秒", "28,232 个本地端口", "6.1.0", "从 87.1% 提高到 99.92%", "错误 `25006`",
      "2023 年 10 月发布的 PgBouncer 1.21.0", "2025 年 1 月的 1.24.0", "2026 年 12 月 15 日发布的 PgBouncer 1.26.2",
      "2026 年 11 月发布的 PostgreSQL 19", "2025 年 11 月 30 日", "85,000 到 131,000", "237 到 394", "最多可将故障切换时间缩短 66%"])
      assert.ok(zh.includes(text), text);
  });

  it("prints arithmetic that follows from its stated inputs in both languages", () => {
    const has = (value: string, chinese = value) => {
      assert.ok(en.includes(value), value);
      assert.ok(zh.includes(chinese), chinese);
    };
    const setup = 6 * 0.5 + 5;
    assert.deepEqual([setup, setup + 2.5, Math.round(setup / (setup + 2.5) * 100)], [8, 10.5, 76]);
    has("76 percent", "76%");
    assert.deepEqual([Math.round(5_000 * 7.6 / 1024), (5_000 * 1.3 / 1024).toFixed(1)], [37, "6.3"]);
    has("37 GiB"); has("6.3 GiB");
    assert.ok(500 * 60 === 30_000 && 30_000 > 28_232);
    assert.deepEqual([1 / 0.0025, 300 * 3, 20 / 0.0025, 40 * 0.005], [400, 900, 8_000, 0.2]);
    has("8,000 queries per second", "8,000 条查询");
    assert.deepEqual([4_000 / 60, 4_000 / (30 * 0.25 * 60 + 60)].map(Math.round), [67, 8]);
    assert.equal(0.5 / 2.5, 0.2);
    assert.deepEqual([40 * 20, 50 * 20, 100 * 20, (500 - 47 - 3) / 50], [800, 1_000, 2_000, 9]);
    assert.deepEqual([20 / 0.5, 1_000 - 20 / 0.5], [40, 960]);
    assert.equal(Math.round(960 * 30 / 1_000), 29);
    assert.equal(Math.round(960 * 0.2 / 10) * 10, 190);
    has("29,000 callers", "29,000 个调用方");
    assert.deepEqual([1_000 * 0.06, 800 * 10 * 0.004], [60, 32]);
    assert.equal(Math.round(20 * 10_000 / 100 / 60), 33);
    assert.deepEqual([Math.round(990 * 0.005), 10 * 2, 10 * (2 - 1) + 1, 200 * (2 - 1) + 1], [5, 20, 11, 201]);
    assert.deepEqual([1_000 * 10 / 200, 6 * 70, 100 * 6, 3 * 6, 1_000_000 / 20_000], [50, 420, 600, 18, 50]);
    has("420 ms", "420 毫秒");
    // Published pgbench results: 100 and 1,000 clients.
    assert.equal(Math.round((1_722_917 / 1_651_516 - 1) * 100), 4);
    assert.deepEqual([[100, 1_651_516], [1_000, 1_722_917]].map(([clients, tps]) => (clients / tps * 1_000).toFixed(2)), ["0.06", "0.58"]);
  });

  it("computes the waiting table with the Erlang C formula it names", () => {
    const wait = (size: number, rate: number, holdMs: number) => {
      const load = rate * holdMs / 1_000;
      if (load >= size) return Infinity;
      let term = 1, sum = 1;
      for (let k = 1; k < size; k++) sum += term *= load / k;
      const tail = term * load / size * size / (size - load);
      return tail / (sum + tail) * holdMs / (size - load);
    };
    const rows = [...en.matchAll(/^\| (\d+) \| ([\d.]+) ms \| (?:([\d.]+) ms|Grows without limit) \|$/gm)];
    assert.deepEqual(rows.map(row => row[1]), ["9", "10", "12", "16"]);
    for (const [, size, ten, twelve] of rows)
      for (const [hold, printed] of [[10, ten], [12, twelve]] as const) {
        const value = wait(Number(size), 800, hold);
        if (printed === undefined) assert.equal(value, Infinity);
        else assert.equal(value.toFixed(printed.split(".")[1]?.length ?? 0), printed);
        assert.match(zh, new RegExp(`^\\| ${size} \\| .*${(printed ?? "无限增长").replace(".", "\\.")}`, "m"));
      }
    assert.ok(wait(10, 800, 12) / wait(10, 800, 10) > 10);
  });

  it("ships five bilingual outlined SVG figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/field-notes\/connection-pools\/([a-z0-9-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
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
    for (const [text, file] of [[en, "connection-pools.png"], [zh, "connection-pools.zh-CN.png"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/connection-pools/${script}`, import.meta.url)), script);
  });

  it("keeps narrative prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
