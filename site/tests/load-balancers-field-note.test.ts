import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { fieldNoteTopicName } from "../src/data/fieldNotes.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const slug = "load-balancers";
const en = read(`../src/content/field-notes/${slug}.md`);
const zh = read(`../src/content/translations/field-notes/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const codeBlocks = (text: string) => text.match(/```[\s\S]*?```/g);
const prose = (text: string) => body(text)
  .replace(/<style>[\s\S]*?<\/style>/g, "")
  .replace(/```[\s\S]*?```/g, "")
  .replace(/`[^`]*`/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const blockTypes = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
  const heading = block.match(/^#{2,3} /);
  if (heading) return heading[0].trim();
  if (block.startsWith("<figure")) return "figure";
  if (block.startsWith("<div") || block.startsWith("</div")) return "region";
  if (block.startsWith("|")) return block.split("\n").map(row => row.split("|").length).join(",");
  if (block.startsWith("```")) return block.split("\n")[0];
  if (block.startsWith("- ")) return `reading:${block.split("\n").length}`;
  return /^\*\*[^*]+[.。"”]\*\*/.test(block) ? "lead" : "paragraph";
});

describe("Load balancer field note", () => {
  it("joins the web request topic with unnumbered titles in both languages", () => {
    const primary = metadata(en);
    const translated = metadata(zh);
    assert.equal(primary.title, "Load Balancers in Production");
    assert.equal(translated.title, "负载均衡器的生产实践");
    for (const title of [primary.title, translated.title])
      assert.doesNotMatch(title, /\d|chapter|part|第.{1,3}[章篇节]/i);
    assert.equal(primary.topic, "What Happens During a Web Request");
    assert.equal(fieldNoteTopicName(primary.topic, "zh-CN"), "一个 Web 请求究竟经历了什么");
    assert.equal(primary.topic, metadata(read("../src/content/field-notes/content-delivery-networks.md")).topic);
    assert.equal(translated.lang, "zh-CN");
    assert.deepEqual([primary.draft, translated.draft], [false, false]);
  });

  it("aligns headings, paragraphs, figures, table cells, code, and links across languages", () => {
    assert.deepEqual(blockTypes(en), blockTypes(zh));
    assert.deepEqual(codeBlocks(en), codeBlocks(zh));
    const links = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)]
      .map(match => match[1].replace(/^\/zh\//, "/"));
    assert.deepEqual(links(en).sort(), links(zh).sort());
    assert.equal(links(zh).length, [...zh.matchAll(/\]\((?:https:|\/zh\/)/g)].length);
    assert.equal((en.match(/^- \[/gm) ?? []).length, 12);
    assert.equal((en.match(/class="table-scroll lb-table"/g) ?? []).length, 4);
  });

  it("keeps the worked examples consistent with their inputs", () => {
    const [peak, safe, fleet] = [100_000, 2_000, 96];
    assert.equal(peak / safe, 50);
    assert.equal(Math.floor(peak / safe * 1.15 / 0.9 * 3 / 2), 95);
    assert.equal(Math.ceil(peak / safe * 1.15 / 0.9 * 3 / 2), fleet);
    assert.equal(Math.ceil(peak / safe * 2 / 0.9 * 3 / 2), 167);
    assert.deepEqual([Math.round(peak / fleet), Math.round(100 * peak / fleet / safe), fleet / 3], [1_042, 52, 32]);
    assert.deepEqual([2, 50].map(kilobytes => peak * kilobytes * 8 / 1e6), [1.6, 40]);
    assert.equal(Math.round(100 * 40 / 41.6), 96);
    assert.equal(20_000 * 120, 2_400_000);
    assert.equal((20 * (19 / 20) ** 24).toFixed(1), "5.8");
    assert.equal(6 * 4 / 20, 1.2);
    assert.deepEqual([1_000 / 0.5, 1_000 / 0.8], [2_000, 1_250]);
    assert.equal(Math.floor(30 * peak / fleet / 1_000), 31);
    assert.equal(Math.round(peak / fleet / 20), 52);
    assert.equal(20 * 5, 100);
    assert.deepEqual([20 * fleet / 5, 2_000 / 5], [384, 400]);
    assert.deepEqual([36, 90].map(healthy => Math.round(peak / healthy)), [2_778, 1_111]);
    assert.equal(Math.round(100 * 50 / fleet), 52);
    assert.equal(Math.max(0.1, 15 / 60), 0.25);
    assert.equal(Math.round(100_000 / 600), 167);
    assert.equal(fleet / 8 * (2 + 5), 84);
    assert.equal(Math.round(8 * 60 / 7), 69);
    assert.equal(Math.round(100 * 2 / 3), 67);
    assert.deepEqual([28_232, 64_000].map(ports => Math.round(ports / 60 / 10) * 10), [470, 1_070]);
    assert.equal(52 * 10, 520);
    for (const text of [en, zh])
      for (const value of ["approx 96", "1,042", "167", "1.6 Gb/s", "40 Gb/s", "5.8", "3.6", "139 ms", "126 ms", "222 ms", "313 ms", "228 ms", "148 ms", "78 ms", "46 ms", "31,000", "384", "2,778", "84", "69", "67", "28,232", "1,070", "520", "1.11", "9.9", "0.3"])
        assert.ok(body(text).includes(value), value);
  });

  it("implements the lookup table and the choice as described", () => {
    const [table, choice] = codeBlocks(en)!.filter(block => block.startsWith("```ts"))
      .map(block => block.replace(/^```ts\n|\n```$/g, ""));
    const hash = (text: string) => {
      let value = 2166136261;
      for (const char of text) value = Math.imul(value ^ char.charCodeAt(0), 16777619) >>> 0;
      value = Math.imul(value ^ (value >>> 16), 0x45d9f3b) >>> 0;
      return (value ^ (value >>> 16)) >>> 0;
    };
    const preference = (backend: string, turn: number, size: number) =>
      (hash(`offset ${backend}`) % size + turn * (hash(`skip ${backend}`) % (size - 1) + 1)) % size;
    const buildTable = new Function("preference", "hash", `${table}; return buildTable;`)(preference, hash);
    const backends = Array.from({ length: 10 }, (_, index) => `server ${index}`);
    const [before, after] = [buildTable(backends, 5003), buildTable(backends.slice(0, 9), 5003)];
    const counts = backends.map(name => before.filter((owner: string) => owner === name).length);
    assert.ok(Math.max(...counts) - Math.min(...counts) <= 1);
    const moved = before.filter((owner: string, slot: number) => owner !== after[slot]).length / 5003;
    assert.ok(moved >= 0.099 && moved < 0.2, `${moved}`);

    const build = (pair: number[]) => new Function("PANIC_THRESHOLD", "ERROR_PENALTY", "twoAtRandom",
      `${choice}; return { pick, cost };`)(0.5, 10, (list: unknown[]) => pair.map(index => list[index % list.length]));
    const server = (changes = {}) => ({
      passesActiveCheck: true, ejected: false, secondsInService: 600, recentErrors: 0, openRequests: 0, weight: 1, ...changes,
    });
    const { cost } = build([0, 1]);
    assert.ok(cost(server({ recentErrors: 1 })) > cost(server({ openRequests: 5 })));
    assert.equal(cost(server({ secondsInService: 15 })), 4);
    const sick = server({ ejected: true });
    const [first, second] = [server({ openRequests: 3 }), server()];
    assert.equal(build([0, 1]).pick([sick, first, second]), second);
    assert.equal(build([0, 0]).pick([sick, server({ ejected: true }), first]), sick);
  });

  it("ships four pairs of outlined vector figures and two PNG share cards", () => {
    for (const [text, lang, pngName] of [[en, "en", `${slug}.png`], [zh, "zh", `${slug}.zh-CN.png`]]) {
      const figures = [...text.matchAll(/<img src="(\/images\/field-notes\/load-balancers\/([a-z-]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)];
      assert.deepEqual(figures.map(([, , name]) => name),
        ["data-paths", "two-tiers", "algorithms", "backend-lifecycle"]);
      for (const [, src, , figureLang, width, height] of figures) {
        assert.equal(figureLang, lang);
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text\b/);
      }
      const card = metadata(text).socialImage;
      assert.equal(card.src, `/social/${pngName}`);
      assert.deepEqual([card.width, card.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${card.src}`, import.meta.url));
      assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });

  it("keeps narration, alt text, and captions free of dash punctuation and stock phrases", () => {
    for (const text of [en, zh]) {
      const { title, description, socialImage } = metadata(text);
      const figureAlts = [...text.matchAll(/<img [^>]+ alt="([^"]+)"/g)].map(match => match[1]);
      const visible = [prose(text), title, description, socialImage.alt, ...figureAlts].join("\n");
      assert.doesNotMatch(visible, /[—–‑；;]|--| - /);
      assert.doesNotMatch(visible, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|nowhere near|pretty much|fine|noticeably|a lot|unblock\w*|low hanging fruit|key takeaway|tl;dr|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bisn['’]t about\b|\bnot about\b/i);
      assert.doesNotMatch(visible, /简而言之|总而言之|综上所述|值得注意的是|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
      assert.doesNotMatch(visible, /[?？]/);
    }
  });
});
