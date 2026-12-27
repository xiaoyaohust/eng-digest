import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parse } from "yaml";

const slug = "collect-tree-leaves-with-dfs";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const articles = ["", "translations/"].map(folder => {
  const source = read(`../src/content/${folder}coding/${slug}.md`);
  const metadata = parse(source.split("---")[1]);
  const body = source.replace(/^---\n[\s\S]*?\n---\n/, "");
  const code = [...body.matchAll(/^```(\w+)\n([\s\S]*?)^```$/gm)].map(match => match[0]);
  const outline = body.replace(/^```(\w+)\n[\s\S]*?^```$/gm, "code:$1").trim()
    .split(/\n\s*\n/).map(block => {
      const prefix = block.match(/^(?:#+ |<figure|code:\w+)/)?.[0];
      return prefix ?? (block.startsWith("|") ? `table:${block.split("\n").length}` : "paragraph");
    });
  const prose = body.replace(/^```\w+\n[\s\S]*?^```$/gm, "")
    .replace(/<[^>]+>|`[^`]*`|\$[^$\n]*\$/g, "").replace(/^\|[ |:-]+\|$/gm, "");
  return { metadata, body, code, outline, prose };
});

test("the Coding guide and its translation have matching structure and ASCII code", () => {
  const [en, zh] = articles;
  assert.deepEqual(en.metadata.languages, ["java", "python"]);
  assert.equal(zh.metadata.lang, "zh-CN");
  assert.deepEqual(zh.outline, en.outline);
  assert.deepEqual(zh.code, en.code);
  assert.deepEqual(en.code.map(block => block.split("\n")[0]), ["```java", "```python", "```text"]);
  for (const block of en.code) assert.match(block, /^[\x00-\x7f]*$/);
  for (const { metadata, prose } of articles) {
    assert.equal(metadata.draft, false);
    assert.doesNotMatch(metadata.title, /^\s*\d|\b(?:chapter|section)\b|第.+[章节篇]/i);
    assert.doesNotMatch(prose, /[—–‑]|--| - /);
  }
  assert.doesNotMatch(en.prose, /\b(?:delve into|leverage|really|truly|unlock|robust|paradigm|roadmap|in short)\b/i);
  assert.doesNotMatch(zh.prose, /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
});

test("localized artwork uses outlined labels and 1200 by 630 social previews", () => {
  for (const [index, { metadata, body }] of articles.entries()) {
    const lang = index === 0 ? "en" : "zh";
    const figure = `/images/coding/${slug}/leaf-order-${lang}.svg`;
    assert.ok(body.includes(`src="${figure}" width="600" height="478"`));
    const svg = read(`../public${figure}`);
    assert.match(svg, /viewBox="0 0 600 478"/);
    assert.match(svg, /<path\b/);
    assert.doesNotMatch(svg, /<text\b/);

    const { src, width, height } = metadata.socialImage;
    const suffix = lang === "en" ? "" : ".zh-CN";
    assert.equal(src, `/social/${slug}${suffix}.png`);
    assert.deepEqual([width, height], [1200, 630]);
    const png = readFileSync(new URL(`../public${src}`, import.meta.url));
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
});
