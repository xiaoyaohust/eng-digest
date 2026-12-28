import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "huan-wen-and-xie-an";
const folder = `/images/personal/${slug}`;
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/personal/${slug}.md`);
const zh = read(`../src/content/translations/personal/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const links = /\[([^\]\n]+)\]\(([^)]+)\)/g;
const blocks = (text: string) => body(text).trim().split(/\n\s*\n/);
const narrative = (text: string) => body(text).split(/\n## (?:References|参考资料)\n/)[0]
  .replace(/<figure>[\s\S]*?<\/figure>/g, "")
  .replace(links, "");

function figureInfo(text: string) {
  return [...body(text).matchAll(/<figure>\s*<a href="([^"]+)"><img src="([^"]+)" width="(\d+)" height="(\d+)"[^>]* alt="([^"]+)"\s*\/><\/a>\s*<figcaption>([^<]+)<\/figcaption>\s*<\/figure>/g)]
    .map(([, href, src, width, height, alt, caption]) => ({ href, src, width, height, alt, caption }));
}

function visibleText(text: string) {
  const data = metadata(text);
  const prose = body(text)
    .replace(links, "$1")
    .replace(/<[^>]+>/g, "")
    .replace(/^- /gm, "");
  return [
    data.title, data.description, data.socialTitle, data.socialDescription, data.socialImage.alt,
    prose, ...figureInfo(text).map(figure => figure.alt),
  ].join("\n");
}

describe("History Talks: Huan Wen and Xie An", () => {
  it("publishes both languages in History Talks within the specified Chinese length", () => {
    const original = metadata(en);
    assert.equal(original.category, "history-talks");
    assert.equal(original.lang, "en");
    assert.equal(original.draft, false);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.equal(personalArticleHref({ id: slug, data: original }), `/personal/history-talks/${slug}/`);
    const chineseCharacters = narrative(zh).match(/\p{Script=Han}/gu)?.length ?? 0;
    assert.ok(chineseCharacters >= 2000 && chineseCharacters <= 3500, `${chineseCharacters} Chinese characters`);
  });

  it("matches sections, paragraphs, figures, and cited sources block by block", () => {
    const outline = (text: string) => blocks(text).map(block => ({
      type: block.startsWith("## ") ? "heading"
        : block.startsWith("<figure>") ? "figure"
          : block.startsWith("- ") ? "references" : "paragraph",
      targets: [...block.matchAll(links)].map(([, , target]) => target.replace(/^\/zh\//, "/")),
    }));
    assert.deepEqual(outline(en), outline(zh));
    assert.equal(outline(en).filter(block => block.type === "heading").length, 6);
    assert.equal(outline(en).filter(block => block.type === "figure").length, 3);
  });

  it("ships three corresponding outlined SVGs in each language", () => {
    for (const [text, lang] of [[en, "en"], [zh, "zh"]]) {
      const figures = figureInfo(text);
      assert.deepEqual(figures.map(figure => figure.src), ["two-figures", "source-paths", "evidence"]
        .map(name => `${folder}/${name}-${lang}.svg`));
      for (const { href, src, width, height, caption } of figures) {
        assert.equal(href, src);
        assert.ok(caption.length > 15);
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.match(svg, /<title[^>]*>[^<]+<\/title>\s*<desc[^>]*>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#[^"]+"/);
        assert.doesNotMatch(svg, /<text\b/);
      }
    }
    const dimensions = (text: string) => figureInfo(text).map(({ width, height }) => [width, height]);
    assert.deepEqual(dimensions(en), dimensions(zh));
  });

  it("points each language at its own 1200 by 630 PNG share image", () => {
    for (const [text, lang] of [[en, "en"], [zh, "zh"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `${folder}/social-${lang}.png`);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.toString("hex", 0, 8), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
      assert.deepEqual([image.width, image.height], [1200, 630]);
    }
  });

  it("has no prohibited phrases, dashes, hyphens, or semicolons in reader facing copy", () => {
    const english = visibleText(en);
    const chinese = visibleText(zh);
    for (const text of [english, chinese]) {
      assert.doesNotMatch(text, /[\p{Dash}\u00ad;；]/u);
      assert.doesNotMatch(text, /\b(?:AI|screenshot|chat log|TL;DR|short version|bottom line|key takeaway)\b|原始对话|聊天记录|提问者/i);
    }
    assert.doesNotMatch(english, /\b(?:delve into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game changing|robust|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|in this digital age|at the end of the day|think outside the box|in short|it['’]s worth noting|what['’]s important is|actually|nowhere near|pretty much|fine|noticeably|a lot)\b|Conclusion:/i);
    assert.doesNotMatch(chinese, /你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|这不仅是[^。！？]*更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结[:：]|不是[^。！？]*而是|既不是[^。！？]*也不是|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底/);
  });
});
