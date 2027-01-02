import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalArticleHref } from "../src/data/personal.ts";

const slug = "dou-jiande-and-li-shimin";
const folder = "/images/personal/dou-jiande-li-shimin";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

function article(path: string, lang: "en" | "zh") {
  const [, frontmatter, body] = read(path).split(/^---\n/m);
  const data = parse(frontmatter);
  const prose = body
    .replace(/<figure>[\s\S]*?<\/figure>/g, "")
    .replace(/\]\([^)]*\)/g, "]");

  return {
    data,
    lang,
    prose,
    outline: body.trim().split(/\n\s*\n/).map(block => {
      if (block.startsWith("## ")) return "heading";
      if (block.startsWith("<figure>")) return "figure";
      if (block.startsWith("1. ")) return "references";
      return "paragraph";
    }),
    links: [...body.matchAll(/\]\(([^)]+)\)/g)].map(match => match[1]),
    figures: [...body.matchAll(/<img src="([^"]+\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(([, src, width, height]) => ({ src, width, height })),
    photos: [...body.matchAll(/<img src="(\/images\/personal\/dou-jiande-and-li-shimin\/[^"]+\.webp)" width="(\d+)" height="(\d+)"/g)]
      .map(([, src, width, height]) => ({ src, width, height })),
    descriptions: [...body.matchAll(/<figcaption>([^<]+)<\/figcaption>| alt="([^"]+)"/g)]
      .map(match => match[1] ?? match[2]),
  };
}

const en = article("../src/content/personal/" + slug + ".md", "en");
const zh = article("../src/content/translations/personal/" + slug + ".md", "zh");
const editions = [en, zh];
const englishFiller = /\b(?:delv\w*|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|in this digital age|at the end of the day|think outside the box|in short|it's worth noting|what's important is|key takeaway|actually|nowhere near|pretty much|fine|noticeably|a lot|short version|bottom line)\b|conclusion:|tl;dr/i;
const chineseFiller = /你的这个观察非常准确|这背后的原因其实非常复杂|这就很能说明问题|真正的问题在于|这不仅是[^。]*更是|从某种意义上来说|值得注意的是|让我们把时间拨回到|历史告诉我们|简而言之|总结：|不是[^。]{0,45}而是|既不是[^。]{0,45}也不是|杠杆|抓手|北极星|赋能|范式|生态|旅程|路线图|归根结底/;

describe("History Talks: Dou Jiande and Li Shimin", () => {
  it("publishes a full bilingual essay in the existing History Talks category", () => {
    assert.equal(en.data.category, "history-talks");
    assert.equal(en.data.lang, "en");
    assert.equal(zh.data.lang, "zh-CN");
    for (const { data } of editions) assert.equal(data.draft, false);
    assert.equal(personalArticleHref({ id: slug, data: en.data }), "/personal/history-talks/" + slug + "/");
    assert.deepEqual(zh.outline, en.outline);
    assert.equal(zh.outline.filter(block => block === "heading").length, 7);
    assert.deepEqual(zh.links, en.links);
    assert.ok(zh.links.length >= 25);
    const chineseCharacters = zh.prose.split("## 参考资料")[0].match(/\p{Script=Han}/gu)?.length ?? 0;
    assert.ok(chineseCharacters >= 2000 && chineseCharacters <= 3500, "Chinese prose length: " + chineseCharacters);
  });

  it("pairs three outlined diagrams and two complete 1200 by 630 PNG cards", () => {
    for (const { lang, data, figures, photos, descriptions } of editions) {
      assert.deepEqual(
        figures.map(figure => figure.src),
        ["families", "motives", "lineage"].map(name => folder + "/" + name + "-" + lang + ".svg"),
      );
      assert.equal(photos.length, 5);
      assert.equal(descriptions.length, 13);
      for (const { src, width, height } of figures) {
        const svg = read("../public" + src);
        assert.ok(svg.includes('width="' + width + '" height="' + height + '" viewBox="0 0 ' + width + " " + height + '"'));
        assert.match(svg, /<title id="title">[^<]+<\/title>/);
        assert.match(svg, /<desc id="description">[^<]+<\/desc>/);
        assert.doesNotMatch(svg, /<text\b/);
      }
      const image = data.socialImage;
      assert.equal(image.src, folder + "/social-" + lang + ".png");
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL("../public" + image.src, import.meta.url));
      assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });

  it("has zero banned punctuation or filler in prose, metadata, captions and figure labels", () => {
    for (const { lang, data, prose, descriptions, figures } of editions) {
      const labels = figures.flatMap(({ src }) => [
        ...read("../public" + src).matchAll(/aria-label="([^"]+)"|<(?:title|desc) id="[^"]+">([^<]+)/g),
      ].map(match => (match[1] ?? match[2]).replace(/&(?:#x[\da-f]+|#\d+|apos|quot|amp|lt|gt);/g, entity => entity === "&#x27;" || entity === "&#39;" || entity === "&apos;" ? "'" : "")));
      const visible = [
        data.title, data.description, data.socialTitle, data.socialDescription, data.socialImage.alt,
        prose, ...descriptions, ...labels,
      ].join("\n");
      assert.deepEqual(visible.match(/[\p{Dash};；]/gu) ?? [], [], lang + " punctuation");
      assert.doesNotMatch(visible, /\bAI\b|截图|聊天记录|提问者|screenshot|chat log/i);
      assert.equal(visible.match(englishFiller)?.[0], undefined, lang + " English filler");
      if (lang === "zh") assert.equal(visible.match(chineseFiller)?.[0], undefined, lang + " Chinese filler");
    }
  });

  it("keeps the checked quotations, dates and corrections in both editions", () => {
    for (const fact of ["我是你嫡亲母舅，难道也跪不成？", "孤家母舅，难道要与外甥交兵么？", "宫内咸称为舅", "神武郡公", "紫金山", "621年5月28日", "8月3日"]) {
      assert.ok(zh.prose.includes(fact), fact);
    }
    for (const fact of ["Zijin Mountain", "Duke of Shenwu Commandery", "everyone in the palace called him uncle", "May 28, 621", "August 3"]) {
      assert.ok(en.prose.includes(fact), fact);
    }
  });
});
