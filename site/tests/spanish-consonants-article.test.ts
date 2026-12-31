import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { chaptersInReadingOrder, groupByLatestArticle, personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "consonants-and-spelling-correspondences";
const vowels = "the-five-spanish-vowels-and-clear-pronunciation";
const alphabet = "the-spanish-alphabet-and-letter-names";
const chapterOne = "building-a-study-plan-and-learning-portfolio";
const topic = "Part 1, Chapter 2: Letters and Basic Pronunciation";
const images = "/images/personal/spanish-consonants";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

function article(id: string, language: "en" | "zh") {
  const folder = language === "zh" ? "translations/personal" : "personal";
  const [, frontmatter, body] = read(`../src/content/${folder}/${id}.md`).split(/^---\n/m);
  const data = parse(frontmatter);
  return { id, data: { ...data, title: data.title as string, topic: data.topic as string, date: new Date(data.date) }, body };
}

const en = article(slug, "en");
const zh = article(slug, "zh");
const variants = [[en, "en"], [zh, "zh"]] as const;
const prose = (body: string) => body
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");

const banned = /\b(?:delv(?:e|es|ed|ing) into|promot\w*|lever\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreak\w*|game[ -]changing|robust\w*|landscape\w*|paradigm\w*|ecosystem\w*|journey\w*|road[ -]?map\w*|in this digital age|at the end of the day|think outside the box|conclusion:|in short|short version:|tl;dr|bottom line|north star|move the needle|nowhere near|the simplest mental model is|it['’]s worth noting|what['’]s important is|pretty much|fine|noticeably|a lot|key takeaway:|unblock\w*|double down|low[ -]hanging fruit)|深入探讨|赋能|抓手|杠杆|北极星|范式|生态|旅程|路线图|值得注意的是|归根结底|简而言之|总而言之/i;

describe("Spanish lesson 2.3", () => {
  it("uses the existing Chapter 2 and links to and from 2.2 in both languages", () => {
    assert.equal(en.data.title, "2.3 Consonants and Spelling Correspondences");
    assert.equal(zh.data.title, "2.3 辅音与拼写对应规律");
    assert.equal(en.data.category, "spanish");
    assert.equal(en.data.topic, topic);
    const earlier = article(chapterOne, "en");
    const groups = chaptersInReadingOrder(groupByLatestArticle(
      [en, article(vowels, "en"), article(alphabet, "en"), earlier],
      entry => entry.data.topic,
    ));
    assert.deepEqual(groups.map(([name]) => name), [earlier.data.topic, topic]);
    assert.deepEqual(
      personalTopicReadingOrder("spanish", topic, groups[1][1]).map(entry => entry.id),
      [alphabet, vowels, slug],
    );
    for (const [entry, language] of variants) {
      assert.equal(entry.data.lang, language === "zh" ? "zh-CN" : "en");
      assert.equal(entry.data.draft, false);
      const prefix = (language === "zh" ? "/zh" : "") + "/personal/spanish/";
      assert.ok(article(vowels, language).body.includes(`](${prefix}${slug}/)`));
      assert.ok(entry.body.includes(`](${prefix}${vowels}/)`));
    }
  });

  it("pairs the modules, Spanish material, IPA, and all ten exercises and answers", () => {
    const modules = (body: string) => body.split(/^## /m).slice(1);
    const structure = (body: string) => body.match(/^### |^<figure>|^<details>|^\| |^> |^- |^\d\. /gm);
    const spanish = (body: string) => [...prose(body).matchAll(/(?<!\*)\*([^*\n]+)\*(?!\*)/g)]
      .map(match => match[1]).sort();
    const ipa = (body: string) => (prose(body)
      .match(/\/[a-zɡθʝʎɲʃʒˈ]+\/|\[[a-zɡθʝʎɲʃʒβɣˈ̞̯]+\]/g) ?? []).sort();
    const englishModules = modules(en.body);
    const chineseModules = modules(zh.body);
    assert.equal(englishModules.length, 8);
    assert.equal(chineseModules.length, 8);
    for (const [i, english] of englishModules.entries()) {
      const chinese = chineseModules[i];
      const label = english.split("\n")[0];
      assert.deepEqual(structure(english), structure(chinese), label);
      assert.deepEqual(spanish(english), spanish(chinese), label);
      assert.deepEqual(ipa(english), ipa(chinese), label);
    }

    const questions = Array.from({ length: 10 }, (_, index) => index + 1);
    for (const [entry, pattern] of [[en, /\*\*Question (\d+)\.\*\*/g], [zh, /\*\*第 (\d+) 题\*\*/g]] as const) {
      const parts = entry.body.split("<details>");
      assert.equal(parts.length, 2);
      for (const part of parts) {
        assert.deepEqual([...part.matchAll(pattern)].map(match => Number(match[1])), questions);
      }
    }
  });

  it("uses labelled scripts and keeps the listening script in the answer section", () => {
    assert.match(en.body, /This lesson includes no audio/);
    assert.match(zh.body, /本节没有附带音频/);
    for (const [entry, language] of variants) {
      const label = language === "en" ? "Audio production script" : "音频制作脚本";
      const [practice, answers] = entry.body.split("<details>");
      assert.deepEqual([...practice.matchAll(new RegExp(`^### ${label} ([A-C])`, "gm"))].map(match => match[1]), ["A", "C"]);
      assert.match(answers, new RegExp(`^### ${label} B`, "m"));
      assert.doesNotMatch(entry.body, /<audio|\.(?:mp3|wav|ogg)\)/i);
    }
  });

  it("contains no banned words or narrative dashes", () => {
    for (const [entry] of variants) {
      const { data, body } = entry;
      const text = [data.title, data.description, data.socialTitle, data.socialDescription, data.socialImage.alt, prose(body)].join("\n");
      assert.doesNotMatch(text, banned);
      assert.doesNotMatch(text, /[-—–;；]/);
    }
  });

  it("ships three outlined SVGs and one 1200 by 630 PNG per language", () => {
    for (const [entry, language] of variants) {
      const figures = [...entry.body.matchAll(/<img src="([^"]+)" width="720" height="(\d+)" alt="[^"]+"/g)];
      assert.deepEqual(figures.map(match => match[1]), ["conditions", "accents", "reading"]
        .map(name => `${images}/${name}-${language}.svg`));
      for (const [, source, height] of figures) {
        const svg = read(`../public${source}`);
        assert.ok(svg.includes(`viewBox="0 0 720 ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text[ >]|\uFFFD/);
      }
      const image = entry.data.socialImage;
      assert.equal(image.src, `${images}/social-${language}.png`);
      assert.deepEqual([image.width, image.height], [1200, 630]);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.subarray(1, 4).toString(), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    }
  });
});
