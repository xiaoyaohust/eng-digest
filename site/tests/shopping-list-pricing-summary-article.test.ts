import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "shopping-list-pricing-summary";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const readArticle = (collection: string) => {
  const [, frontmatter, body] = read("../src/content/" + collection + "/" + slug + ".md")
    .split(/^---\s*$/m);
  const fences = [...body.matchAll(/^```(\w+)\n([\s\S]*?)^```$/gm)];
  const figures = [...body.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
  return { metadata: parse(frontmatter), body, fences, figures };
};

const en = readArticle("coding");
const zh = readArticle("translations/coding");

describe("Shopping List Pricing Summary coding guide", () => {
  it("keeps both translations aligned and all code blocks identical and ASCII", () => {
    const outline = (body: string) => body.replace(/^```(\w+)\n[\s\S]*?^```$/gm, "code:$1")
      .trim().split(/\n\s*\n/).map(block => {
        if (block.startsWith("#")) return block.split(" ")[0];
        if (block.startsWith("<figure")) return "figure";
        if (block.startsWith("code:")) return block;
        if (/^(?:\||\d+\. |- )/.test(block.split("\n")[0]))
          return [block[0], block.split("\n").length];
        return "paragraph";
      });
    assert.deepEqual(outline(en.body), outline(zh.body));
    assert.deepEqual(en.fences.map(fence => fence[1]), ["java", "python", "text"]);
    assert.deepEqual(en.fences.map(fence => fence[0]), zh.fences.map(fence => fence[0]));
    for (const [, , code] of en.fences) assert.match(code, /^[\x00-\x7f]*$/);
  });

  it("uses unnumbered titles and passes Coding prose restrictions", () => {
    const prose = (body: string) => body.replace(/^```\w+\n[\s\S]*?^```$/gm, "")
      .replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "").replace(/^\|[ |:-]+\|$/gm, "");
    for (const { body, metadata } of [en, zh]) {
      assert.equal(metadata.draft, false);
      assert.doesNotMatch(metadata.title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
      assert.doesNotMatch(prose(body), /[—–‑]|--| - |\$/);
    }
    assert.doesNotMatch(prose(en.body), /\p{Script=Han}/u);
    assert.doesNotMatch(prose(en.body), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|bottom line|key takeaway|in short)\b|at the end of the day|Conclusion:|it['’]s worth noting|what['’]s important is|isn['’]t about/i);
    assert.doesNotMatch(prose(zh.body), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
    assert.deepEqual(en.metadata.languages, ["java", "python"]);
    assert.equal(zh.metadata.lang, "zh-CN");
  });

  it("provides two localized outlined diagrams and a 1200 by 630 card per language", () => {
    const figureNames = (figures: RegExpMatchArray[]) =>
      figures.map(([, src]) => src.replace(/-(?:en|zh)\.svg$/, ""));
    assert.equal(en.figures.length, 2);
    assert.deepEqual(figureNames(en.figures), figureNames(zh.figures));
    for (const { figures, metadata } of [en, zh]) {
      for (const [, src, width, height] of figures) {
        const svg = read("../public" + src);
        assert.ok(svg.includes('viewBox="0 0 ' + width + ' ' + height + '"'), src);
        assert.match(svg, /<title>.+<\/title><desc>.+<\/desc>/);
        assert.match(svg, /<use /);
        assert.doesNotMatch(svg, /<text\b/);
      }
      const { src, width, height } = metadata.socialImage;
      const png = readFileSync(new URL("../public" + src, import.meta.url));
      assert.deepEqual([width, height], [1200, 630]);
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [width, height]);
    }
  });
});
