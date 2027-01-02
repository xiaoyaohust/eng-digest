import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "why-fragile-human-infants-survived";
const folder = `/images/personal/${slug}`;
const articles = [
  { locale: "en", folder: "personal", suffix: "en", socialSuffix: "" },
  { locale: "zh-CN", folder: "translations/personal", suffix: "zh", socialSuffix: ".zh-CN" },
].map(({ locale, folder, suffix, socialSuffix }) => {
  const source = readFileSync(new URL(`../src/content/${folder}/${slug}.md`, import.meta.url), "utf8");
  const [, frontmatter, body] = source.split(/^---\s*$/m);
  return { locale, suffix, socialSuffix, data: parse(frontmatter), body: body.trim() };
});

const blocks = (body: string) => body.split(/\n\s*\n/);
const links = (block: string) => [...block.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]);
const prose = (body: string) => body.replace(/\]\([^)]*\)/g, "]").replace(/<[^>]+>/g, "").replace(/^- /gm, "");
const figures = ["birth", "care", "risk"];

describe("History Talks: how fragile human infants survived", () => {
  it("publishes both languages in the existing History Talks category", () => {
    const [english, chinese] = articles;
    assert.equal(english.data.category, "history-talks");
    assert.equal(personalArticleHref({ id: slug, data: english.data }), `/personal/history-talks/${slug}/`);
    for (const { data, locale } of articles) {
      assert.equal(data.lang, locale);
      assert.equal(data.draft, false);
    }
    const main = chinese.body.split("## 参考资料")[0].replace(/<figure>[\s\S]*?<\/figure>/g, "");
    const han = (prose(main).match(/\p{Script=Han}/gu) ?? []).length;
    assert.ok(han >= 2400 && han <= 3500, `Chinese body contains ${han} Han characters`);
  });

  it("pairs every section, paragraph, figure, and set of sources", () => {
    const outlines = articles.map(({ body }) => blocks(body).map(block => {
      const kind = block.startsWith("## ") ? "heading"
        : block.startsWith("<figure>") ? "figure"
        : block.startsWith("- ") ? "references" : "paragraph";
      return { kind, links: links(block) };
    }));
    assert.deepEqual(outlines[0], outlines[1]);
    assert.equal(outlines[0].filter(({ kind }) => kind === "heading").length, 6);
  });

  it("ships three localized responsive illustrations and a matching share card per language", () => {
    for (const { body, data, locale, suffix, socialSuffix } of articles) {
      const illustrations = [...body.matchAll(/<figure>\s*<img src="([^"]+\.svg)" width="(\d+)" height="(\d+)" alt="([^"]+)"[^>]*>\s*<figcaption>([^<]+)<\/figcaption>\s*<\/figure>/g)];
      assert.deepEqual(illustrations.map(match => match[1]),
        figures.map(name => `${folder}/${name}-${suffix}.svg`));
      for (const [, src, width, height] of illustrations) {
        const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
        assert.ok(svg.includes(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
        assert.ok(svg.includes(`xml:lang="${locale}"`));
        assert.doesNotMatch(svg, /<text\b/);
      }
      const expected = `/social/${slug}${socialSuffix}.png`;
      assert.equal(data.socialImage.src, expected);
      const png = readFileSync(new URL(`../public${expected}`, import.meta.url));
      assert.equal(png.toString("hex", 0, 8), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
      assert.deepEqual([data.socialImage.width, data.socialImage.height], [1200, 630]);
    }
  });

  it("keeps the body, figure labels and metadata clear of forbidden punctuation and phrases", () => {
    const english = /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|in this digital age|at the end of the day|think outside the box|in short|it['’]s worth noting|what['’]s important is|key takeaways?|actually|nowhere near|pretty much|fine|noticeably|a lot|short version|bottom line)\b|\bconclusion\s*:|\bAI\b/i;
    const chinese = /你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|不仅是|更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结\s*[：:]|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底|不是[^。！？\n]{0,45}而是|既不是[^。！？\n]{0,45}也不是|截图|聊天记录|提问者/;
    for (const { body, data, suffix } of articles) {
      const articleText = [data.title, data.description, data.socialTitle, data.socialDescription,
        data.socialImage.alt, prose(body), ...[...body.matchAll(/ alt="([^"]+)"/g)].map(match => match[1])];
      const figureText = figures.flatMap(name => {
        const svg = readFileSync(new URL(`../public${folder}/${name}-${suffix}.svg`, import.meta.url), "utf8");
        return [...svg.matchAll(/aria-label="([^"]+)"/g)].map(match => match[1]);
      });
      const visible = [...articleText, ...figureText].join("\n");
      assert.doesNotMatch(visible, /[\p{Dash_Punctuation}\u2212\u00ad;；]|TL;DR/iu);
      assert.doesNotMatch(visible, english);
      assert.doesNotMatch(visible, chinese);
    }
  });
});
