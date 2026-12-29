import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { chaptersInReadingOrder, groupByLatestArticle, personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "the-five-spanish-vowels-and-clear-pronunciation";
const previous = "the-spanish-alphabet-and-letter-names";
const chapterOne = "building-a-study-plan-and-learning-portfolio";
const images = "/images/personal/spanish-vowels";
const topic = "Part 1, Chapter 2: Letters and Basic Pronunciation";
const directory = "/personal/spanish/";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

function article(id: string, lang: "en" | "zh") {
  const text = read(`../src/content/${lang === "zh" ? "translations/" : ""}personal/${id}.md`);
  const [, frontmatter, body] = text.split(/^---\n/m);
  const data = parse(frontmatter);
  return { id, data: { ...data, date: new Date(data.date) }, body };
}

const en = article(slug, "en");
const zh = article(slug, "zh");
const withoutLinkTargets = (body: string) => body.replace(/\]\([^)]*\)/g, "]");
const prose = (body: string) => withoutLinkTargets(body)
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const banned = /\b(?:delv(?:e|es|ed|ing) into|promot\w*|lever\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreak\w*|game[ -]changing|robust\w*|landscape\w*|paradigm\w*|ecosystem\w*|journey\w*|road[ -]?map\w*|in this digital age|at the end of the day|think outside the box|conclusion:|in short|short version:|tl;dr|bottom line|north star|move the needle|nowhere near|the simplest mental model is|it['’]s worth noting|what['’]s important is|pretty much|noticeably|key takeaway:|unblock\w*|double down|low hanging fruit)|深入探讨|赋能|抓手|杠杆|北极星|范式|生态|旅程|路线图|值得注意的是|归根结底|简而言之|总而言之/i;

describe("Spanish lesson 2.2", () => {
  it("follows 2.1 in the existing Spanish Learning chapter and links both ways", () => {
    assert.equal(en.data.category, "spanish");
    assert.equal(en.data.topic, topic);
    assert.equal(en.data.title, "2.2 The Five Vowels and Clear Pronunciation");
    assert.equal(zh.data.title, "2.2 五个元音与清晰发音");
    assert.equal(en.data.lang, "en");
    assert.equal(zh.data.lang, "zh-CN");
    assert.equal(en.data.draft, false);
    assert.equal(zh.data.draft, false);
    const alphabet = article(previous, "en");
    const earlier = article(chapterOne, "en");
    const groups = chaptersInReadingOrder(groupByLatestArticle([en, alphabet, earlier], entry => entry.data.topic as string));
    assert.deepEqual(groups.map(([name]) => name), [earlier.data.topic, topic]);
    assert.deepEqual(personalTopicReadingOrder("spanish", topic, groups[1][1]).map(entry => entry.id), [previous, slug]);
    for (const lang of ["en", "zh"] as const) {
      const prefix = (lang === "zh" ? "/zh" : "") + directory;
      assert.ok(article(previous, lang).body.includes(`](${prefix}${slug}/)`));
      assert.ok(article(slug, lang).body.includes(`](${prefix}${previous}/)`));
    }
  });

  it("matches module structure, Spanish material, IPA, and all ten question and answer numbers", () => {
    const modules = (body: string) => body.split("\n## ").slice(1);
    const structure = (body: string) => body.match(/^#{2,3} |^<figure>|^<details>|^\| |^> |^- |^\d\. /gm);
    const examples = (body: string) => [...body.matchAll(/(?<!\*)\*([^*\n]+)\*(?!\*)/g)]
      .map(match => match[1]).sort();
    const ipa = (body: string) => (prose(body)
      .match(/\/[a-zɡθɾɤəɪʊˈʃ]+\/|\[(?:ɤ|uo|u|j|ə|i̯)\]/g) ?? []).sort();
    const englishModules = modules(en.body);
    const chineseModules = modules(zh.body);
    assert.equal(englishModules.length, 8);
    assert.equal(chineseModules.length, 8);
    for (const [i, english] of englishModules.entries()) {
      const chinese = chineseModules[i];
      assert.deepEqual(structure(english), structure(chinese));
      assert.deepEqual(examples(english), examples(chinese), english.split("\n")[0]);
      assert.deepEqual(ipa(english), ipa(chinese), english.split("\n")[0]);
    }

    const expected = Array.from({ length: 10 }, (_, index) => index + 1);
    for (const [entry, question] of [[en, /\*\*Question (\d+)\.\*\*/g], [zh, /\*\*第 (\d+) 题\*\*/g]] as const) {
      assert.equal(entry.body.match(/<details>/g)?.length, 1);
      for (const part of entry.body.split("<details>")) {
        assert.deepEqual([...part.matchAll(question)].map(match => Number(match[1])), expected);
      }
    }
  });

  it("labels all six scripts and explains the absence of audio", () => {
    assert.match(en.body, /This lesson includes no audio/);
    assert.match(zh.body, /本节没有附带音频/);
    assert.deepEqual([...en.body.matchAll(/^### Audio production script ([A-F])/gm)].map(match => match[1]), [..."ABCDEF"]);
    assert.deepEqual([...zh.body.matchAll(/^### 音频制作脚本 ([A-F])/gm)].map(match => match[1]), [..."ABCDEF"]);
    for (const { body } of [en, zh]) assert.doesNotMatch(body, /<audio|\.(?:mp3|wav|ogg)\)/i);
  });

  it("uses no banned language or narrative dashes", () => {
    for (const { data, body } of [en, zh]) {
      const text = [data.title, data.description, data.socialTitle, data.socialDescription, data.socialImage.alt, prose(body)].join("\n");
      assert.doesNotMatch(text, banned);
      assert.doesNotMatch(text, /[-—–;；]/);
    }
  });

  it("ships three outlined figures and a 1200 by 630 social card per language", () => {
    for (const [entry, lang] of [[en, "en"], [zh, "zh"]] as const) {
      const figures = [...entry.body.matchAll(/<img src="([^"]+)" width="720" height="(\d+)" alt="[^"]+"/g)];
      assert.deepEqual(figures.map(match => match[1]), ["triangle", "contrast", "switch"].map(name => `${images}/${name}-${lang}.svg`));
      for (const [, src, height] of figures) {
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`viewBox="0 0 720 ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text[ >]|\uFFFD/);
      }

      const image = entry.data.socialImage;
      assert.equal(image.src, `${images}/social-${lang}.png`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.subarray(1, 4).toString(), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });
});
