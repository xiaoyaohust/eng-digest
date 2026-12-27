import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { groupByLatestArticle, newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "timeouts";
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
  .replace(/^- /gm, "");

describe("Timeouts field note", () => {
  it("joins the networking topic as the newest note with untitled numbering in both languages", () => {
    const data = metadata(en);
    assert.equal(data.title, "Timeouts in Production");
    assert.equal(metadata(zh).title, "超时机制的生产实践");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.topic, "Computer Networking Fundamentals");
    assert.equal(data.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    const entries = ["rpc-rest-and-grpc", "server-sent-events", "connection-pools", slug].map(id => {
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
    for (const link of ["/field-notes/connection-pools/", "/field-notes/dns-resolution-caching-and-failure/", "/field-notes/keep-alive-reuse-probes-and-timeouts/", "/field-notes/rpc-rest-and-grpc/", "/field-notes/long-polling/"]) assert.ok(links(en).includes(link), link);
    const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
    assert.deepEqual(code(en), code(zh));
    assert.equal((en.match(/class="table-scroll"/g) ?? []).length, 13);
    assert.equal((zh.match(/class="table-scroll"/g) ?? []).length, 13);
    assert.equal((en.split("## Further Reading\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.equal((zh.split("## 延伸阅读\n")[1].match(/^- \[/gm) ?? []).length, 12);
    assert.ok(prose(en).split(/\s+/).length >= 9000);
    assert.ok((zh.match(/[\u3400-\u9fff]/g) ?? []).length >= 10000);
  });

  it("states product defaults and dated developments that match the sources", () => {
    for (const text of ["`tcp_retries2 = 15`", "924.6 seconds", "`tcp_syn_linear_timeouts = 4`", "300 seconds since version 18", "error `57014`", "Error `55P03`", "Error `25P03`", "`25P02`",
      "about 6,200 requests per second", "by 65 percent", "from 1,800 ms to 74 ms", "Seventh preview in JDK 27", "`H3_REQUEST_CANCELLED`", "`H3_REQUEST_REJECTED`"])
      assert.ok(en.toLowerCase().includes(text.toLowerCase()), text);
    for (const text of ["`tcp_retries2 = 15`", "924.6 秒", "`tcp_syn_linear_timeouts = 4`", "版本 18 起为 300 秒", "错误 `57014`", "错误 `55P03`", "错误 `25P03`", "`25P02`",
      "约 6,200 个请求", "平均减少了 65%", "从 1,800 毫秒降到 74 毫秒", "JDK 27 中第七次预览", "`H3_REQUEST_CANCELLED`", "`H3_REQUEST_REJECTED`"])
      assert.ok(zh.includes(text), text);
  });

  it("prints arithmetic that follows from its stated inputs in both languages", () => {
    const has = (value: string, chinese = value) => {
      assert.ok(en.includes(value), value);
      assert.ok(zh.includes(chinese), chinese);
    };
    const near = (value: number, expected: number) => assert.ok(Math.abs(value - expected) < 1e-9 * expected, `${value} != ${expected}`);
    // The opening outage: one request in ten needs the silent dependency.
    near(500 * 0.04, 20); near(450 * 0.04, 18);
    assert.ok((200 - 20) / 50 < 4);
    assert.equal(50 * 30, 1_500);
    has("1,500 calls are stuck", "卡住的调用有 1,500 个");
    assert.equal(5 / 0.002, 2_500);
    // Phase limits in Figure 1 allow more than the one second deadline.
    assert.equal([100, 150, 250, 250, 600].reduce((sum, limit) => sum + limit), 1_350);
    has("1,350");
    // SYN retransmission: each wait doubles from one second, after a linear start on newer kernels.
    const sends = (linear: number) => {
      const times: number[] = [];
      let at = 0;
      for (let i = 0; i < linear; i++) times.push(at += 1);
      for (let i = 0, wait = 1; i <= 6; i++, wait *= 2) times.push(at += wait);
      return times;
    };
    for (const [linear, tail] of [[0, 127], [4, 131]]) {
      const times = sends(linear);
      assert.equal(times.at(-1), tail);
      has(`| ${times.slice(0, -1).join(", ")} | ${tail} seconds |`, `| ${times.slice(0, -1).join(", ")} | ${tail} 秒 |`);
    }
    // tcp_retries2 = 15: sixteen waits that double from 200 ms and stop at 120 s.
    near(Array.from({ length: 16 }, (_, i) => Math.min(0.2 * 2 ** i, 120)).reduce((a, b) => a + b), 924.6);
    // Timer population and wheel position.
    assert.equal(50_000 * 4, 200_000);
    assert.deepEqual([200_000 * 0.04, 200_000 * 30].map(Math.round), [8_000, 6_000_000]);
    has("6 million", "600 万");
    assert.equal(Math.ceil(Math.log2(200_000)), 18);
    assert.equal(Math.floor(1_500 / 64), 23);
    has("slot 23", "第 23 格");
    // Fixed limits against a propagated deadline.
    const budget = 1_000 - 150 - 20;
    assert.deepEqual([budget, 150 + budget, 150 + 2_500, 150 + 2_500 - 1_000, 200 * 2.5, Math.round(200 * budget / 1_000), budget - 400], [830, 980, 2_650, 1_650, 500, 166, 430]);
    has("1,650 ms of work", "1,650 毫秒没有人会读的工作");
    has("166 requests", "166 个请求");
    has("430 ms", "430 毫秒");
    // Ambiguous charges, retry load, and hung requests.
    near(1_000_000 * 0.001 / 2, 500);
    assert.deepEqual([900 * 3, 1_000 * 0.05 * 30, 3 ** 3, 3 ** 5], [2_700, 1_500, 27, 243]);
    // Nested limits.
    assert.equal(2 * 300 + 50 + 100 + 50, 800);
    has("at least 800 ms", "至少要有 800 毫秒");
    assert.equal(((1 - 0.999 ** 3) * 100).toFixed(1), "0.3");
    assert.equal(Math.round((1 - 0.99 ** 100) * 100), 63);
    has("63 percent", "63%");
  });

  it("computes the limit table from the latency distribution it names", () => {
    // Upper tail of the standard normal by Simpson's rule.
    const tail = (z: number) => {
      const steps = 4_000, top = 12, h = (top - z) / steps;
      const f = (x: number) => Math.exp(-x * x / 2) / Math.sqrt(2 * Math.PI);
      let sum = f(z) + f(top);
      for (let i = 1; i < steps; i++) sum += f(z + i * h) * (i % 2 ? 4 : 2);
      return sum * h / 3;
    };
    const sigma = Math.log(200 / 20) / 2.3263478740;
    const share = (limit: number, slowdown = 1) => tail(Math.log(limit / (20 * slowdown)) / sigma) * 100;
    const rows = [...en.matchAll(/^\| ([\d,]+) ms \| (under )?([\d.]+)% \| (under )?([\d.]+)% \| ([\d,]+) \| ([\d,]+) \|$/gmi)];
    assert.deepEqual(rows.map(row => row[1]), ["50", "100", "200", "400", "1,000", "5,000"]);
    const number = (text: string) => Number(text.replaceAll(",", ""));
    for (const [, limit, below, normal, belowSlow, slow, once, twice] of rows) {
      for (const [printed, under, slowdown] of [[normal, below, 1], [slow, belowSlow, 3]] as const) {
        const value = share(number(limit), slowdown);
        if (under) assert.ok(value < Number(printed), `${limit}: ${value}`);
        else assert.equal(value.toFixed(printed.split(".")[1].length), printed);
      }
      assert.equal(number(once), 400 * number(limit) / 1_000);
      assert.equal(number(twice), 2 * number(once));
      assert.ok(zh.includes(`| ${limit} 毫秒 | ${below ? "低于 " : ""}${normal}% | ${belowSlow ? "低于 " : ""}${slow}% | ${once} | ${twice} |`), limit);
    }
    const mean = 20 * Math.exp(sigma ** 2 / 2);
    assert.deepEqual([Math.round(mean), Math.round(20 * Math.exp(sigma * 3.0902323))], [33, 426]);
    assert.ok(share(2 * mean) > 10);
  });

  it("ships five bilingual outlined SVG figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/field-notes\/timeouts\/([a-z0-9-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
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
    for (const [text, file] of [[en, "timeouts.png"], [zh, "timeouts.zh-CN.png"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/social/${file}`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/timeouts/${script}`, import.meta.url)), script);
  });

  it("keeps narrative prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|key takeaway|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is/i);
    assert.doesNotMatch(prose(en), /\bisn['’]t about\b|\bnot about\b/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });
});
