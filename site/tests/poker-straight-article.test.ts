import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parse } from "yaml";

const slug = "poker-straight";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const editions = ["coding", "translations/coding"].map(section => {
  const source = read(`../src/content/${section}/${slug}.md`);
  const [, frontmatter, body] = source.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/)!;
  return { metadata: parse(frontmatter), body };
});

const code = (body: string) => body.match(/^```(?:java|python)\n[\s\S]*?^```$/gm);
const layout = (body: string) => body.replace(/^```([\s\S]*?)^```$/gm, "```").trim()
  .split(/\n\s*\n/).map(block => block.match(/^(?:## |<figure>|<\/?div\b|\| |```)/)?.[0] ?? "paragraph");

test("the poker straight editions share the same structure and runnable code", () => {
  const [en, zh] = editions;
  assert.deepEqual(en.metadata.languages, ["java", "python"]);
  assert.equal(zh.metadata.lang, "zh-CN");
  assert.deepEqual(layout(en.body), layout(zh.body));
  const snippets = code(en.body)!;
  assert.equal(snippets.length, 2);
  assert.deepEqual(code(zh.body), snippets);
  for (const snippet of snippets) {
    assert.doesNotMatch(snippet, /[^\x00-\x7F]|\b(?:sort|sorted)\s*\(/);
    const solver = snippet.split(/public static void main|if __name__/)[0];
    assert.doesNotMatch(solver, /(?:<|==|!=)\s*5\b|\[4\]/);
  }
});

test("both poker straight editions ship outlined figures, full size cards, and clean prose", () => {
  for (const [index, { metadata, body }] of editions.entries()) {
    const lang = index === 0 ? "en" : "zh";
    const suffix = index === 0 ? "" : ".zh-CN";
    assert.equal(metadata.draft, false);
    assert.doesNotMatch(metadata.title, /\d|\bchapter\b|\bpart\b|第.{1,3}[章篇节]/i);
    const figures = [...body.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)".*? alt="([^"]+)"/g)];
    assert.deepEqual(figures.map(([, src]) => src), ["ace-runs", "linear-scan"].map(
      stem => `/images/coding/${slug}/${stem}-${lang}.svg`,
    ));
    for (const [, src, width, height] of figures) {
      const svg = read(`../public${src}`);
      assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
      assert.match(svg, /<use href="#g/);
      assert.doesNotMatch(svg, /<text\b/);
    }

    const { src, width, height, alt } = metadata.socialImage;
    assert.equal(src, `/social/${slug}${suffix}.png`);
    assert.deepEqual([width, height], [1200, 627]);
    const png = readFileSync(new URL(`../public${src}`, import.meta.url));
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [width, height]);

    const prose = body.replace(/^```[\s\S]*?^```/gm, "").replace(/`[^`]*`/g, "")
      .replace(/^\|[\s|-]+\|\s*$/gm, "").replace(/<[^>]+>/g, "");
    const visible = [metadata.title, metadata.description, alt, ...figures.map(figure => figure[4]), prose].join("\n");
    assert.doesNotMatch(visible, /[—–‑；;]|--| - /);
    assert.doesNotMatch(visible, /\b(?:delve into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|levers?|north star|move the needle|double down|key takeaway|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:/i);
    assert.doesNotMatch(visible, /简而言之|总而言之|综上所述|值得注意的是|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  }
});
