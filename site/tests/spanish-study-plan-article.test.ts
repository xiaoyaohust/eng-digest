import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { personalTopicReadingOrder } from "../src/lib/contentOrdering.ts";

const slug = "building-a-study-plan-and-learning-portfolio";
const previous = "training-listening-speaking-reading-writing-together";
const topic = "Part 1, Chapter 1: Getting to Know Spanish and Planning Your Study";
const images = "/images/personal/spanish-study-plan";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const article = (id: string, lang: "en" | "zh") => {
  const text = read(`../src/content/${lang === "zh" ? "translations/" : ""}personal/${id}.md`);
  const [, frontmatter, body] = text.split(/^---\n/m);
  return { data: parse(frontmatter), body, id };
};
const en = article(slug, "en");
const zh = article(slug, "zh");

const prose = (body: string) => body.replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const banned = /\b(?:delv(?:e|es|ed|ing) into|promot(?:e|es|ed|ing|ion|ions)|lever\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game[ -]changing|robust\w*|landscape\w*|paradigm\w*|ecosystem\w*|journey\w*|road[ -]?map\w*|in this digital age|at the end of the day|think outside the box|conclusion:|in short|short version:|tl;dr|bottom line|north star|move the needle|nowhere near|the simplest mental model is|it['’]s worth noting|what['’]s important is)|深入探讨|赋能|抓手|杠杆|北极星|范式|生态|旅程|路线图|值得注意的是|归根结底|简而言之|总而言之/i;

describe("Spanish lesson 1.4", () => {
  it("publishes both translations in the existing chapter after 1.3", () => {
    assert.equal(en.data.category, "spanish");
    assert.equal(en.data.topic, topic);
    assert.equal(en.data.lang, "en");
    assert.equal(zh.data.lang, "zh-CN");
    assert.equal(zh.data.title, "1.4 建立学习计划与个人学习档案");
    assert.equal(en.data.draft, false);
    assert.equal(zh.data.draft, false);
    const earlier = [
      "where-spanish-is-spoken-and-regional-differences",
      "main-difficulties-for-chinese-speakers",
      previous,
    ].map(id => article(id, "en"));
    assert.deepEqual(personalTopicReadingOrder("spanish", topic, [en, ...earlier.slice().reverse()]),
      [...earlier, en]);
    for (const lang of ["en", "zh"] as const) {
      const prefix = lang === "en" ? "" : "/zh";
      assert.ok(article(previous, lang).body.includes(`](${prefix}/personal/spanish/${slug}/)`));
      assert.ok(article(slug, lang).body.includes(`](${prefix}/personal/spanish/${previous}/)`));
    }
  });

  it("keeps matching modules, Spanish material, exercises, and answer numbering", () => {
    assert.equal(en.body.match(/^## /gm)?.length, 8);
    const structure = (body: string) => body.match(/^#{2,3} |^<figure>|^<details>|^\| |^> /gm);
    assert.deepEqual(structure(en.body), structure(zh.body));
    const examples = (body: string) => [...body.matchAll(/(?<!\*)\*([^*\n]+)\*(?!\*)/g)]
      .map(match => match[1])
      .filter(span => !/^(Spanish from Zero to Advanced|Preparing from Zero|Getting to Know Spanish and Planning Your Study|Diccionario de la lengua española|Letters and Basic Pronunciation|The Alphabet and Letter Names)$/.test(span))
      .sort();
    assert.deepEqual(examples(en.body), examples(zh.body));
    const expected = Array.from({ length: 10 }, (_, index) => index + 1);
    for (const [entry, question] of [[en, /\*\*Question (\d+)\.\*\*/g], [zh, /\*\*第 (\d+) 题\*\*/g]] as const) {
      const [exercises, answers] = entry.body.split("<details>");
      for (const section of [exercises, answers]) {
        assert.deepEqual([...section.matchAll(question)].map(match => Number(match[1])), expected);
      }
    }
  });

  it("uses no banned language or narrative dashes", () => {
    for (const entry of [en, zh]) {
      assert.doesNotMatch(prose(entry.body), banned);
      assert.doesNotMatch(prose(entry.body), /[—–]| - /);
    }
  });

  it("ships three readable outlined figures and a 1200 by 630 PNG per language", () => {
    for (const [entry, lang] of [[en, "en"], [zh, "zh"]] as const) {
      const figures = [...entry.body.matchAll(/<img src="([^"]+)" width="720" height="(\d+)" alt="[^"]+"/g)];
      assert.deepEqual(figures.map(match => match[1]),
        ["week", "portfolio", "restart"].map(name => `${images}/${name}-${lang}.svg`));
      for (const [, src, height] of figures) {
        const svg = read(`../public${src}`);
        assert.ok(svg.includes(`viewBox="0 0 720 ${height}"`));
        assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
        assert.match(svg, /<use href="#g/);
        assert.doesNotMatch(svg, /<text[ >]/);
      }
      const image = entry.data.socialImage;
      assert.equal(image.src, `${images}/social-${lang}.png`);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.equal(png.subarray(1, 4).toString(), "PNG");
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [image.width, image.height]);
      assert.deepEqual([image.width, image.height], [1200, 630]);
    }
  });
});
