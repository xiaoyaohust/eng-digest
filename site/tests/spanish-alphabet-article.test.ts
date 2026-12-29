import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { chaptersInReadingOrder, groupByLatestArticle } from "../src/lib/contentOrdering.ts";

const slug = "the-spanish-alphabet-and-letter-names";
const previous = "building-a-study-plan-and-learning-portfolio";
const topic = "Part 1, Chapter 2: Letters and Basic Pronunciation";
const images = "/images/personal/spanish-alphabet";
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

describe("Spanish lesson 2.1", () => {
  it("opens chapter 2 in the existing column after chapter 1", () => {
    assert.equal(en.data.category, "spanish");
    assert.equal(en.data.topic, topic);
    assert.equal(en.data.lang, "en");
    assert.equal(zh.data.lang, "zh-CN");
    assert.equal(en.data.title, "2.1 The Alphabet and Letter Names");
    assert.equal(zh.data.title, "2.1 字母表与字母名称");
    assert.equal(en.data.draft, false);
    assert.equal(zh.data.draft, false);
    const last = article(previous, "en");
    const groups = chaptersInReadingOrder(groupByLatestArticle([en, last], entry => entry.data.topic as string));
    assert.deepEqual(groups.map(([name]) => name), [last.data.topic, topic]);
    for (const lang of ["en", "zh"] as const) {
      const prefix = lang === "en" ? "" : "/zh";
      assert.ok(article(previous, lang).body.includes(`](${prefix}/personal/spanish/${slug}/)`));
      assert.ok(article(slug, lang).body.includes(`](${prefix}/personal/spanish/${previous}/)`));
    }
  });

  it("lists the 27 letters in order with the recommended names", () => {
    const names = "a be ce de e efe ge hache i jota ka ele eme ene eñe o pe cu erre ese te u uve uve_doble equis ye zeta"
      .split(" ").map(name => name.replace("_", " "));
    for (const { body } of [en, zh]) {
      const rows = [...body.matchAll(/^\| ([A-ZÑ])\u00a0([a-zñ]) \| \*([^*]+)\* \| \//gm)];
      assert.equal(rows.map(row => row[2]).join(""), "abcdefghijklmnñopqrstuvwxyz");
      assert.ok(rows.every(row => row[1].toLowerCase() === row[2]));
      assert.deepEqual(rows.map(row => row[3]), names);
    }
  });

  it("keeps matching modules, Spanish material, IPA, exercises, and answer numbering", () => {
    assert.equal(en.body.match(/^## /gm)?.length, 8);
    const structure = (body: string) => body.match(/^#{2,3} |^<figure>|^<details>|^\| |^> |^- |^\d\. /gm);
    assert.deepEqual(structure(en.body), structure(zh.body));
    const examples = (body: string) => [...body.matchAll(/(?<!\*)\*([^*\n]+)\*(?!\*)/g)]
      .map(match => match[1])
      .filter(span => !/^(Spanish from Zero to Advanced|Preparing from Zero|Letters and Basic Pronunciation|Five Vowels and Clear Pronunciation|Ortografía(?: de la lengua española)?|Diccionario panhispánico de dudas|Plan curricular)$/.test(span))
      .sort();
    assert.deepEqual(examples(en.body), examples(zh.body));
    const ipa = (body: string) => (prose(body).match(/\/[a-zɡθɾʝɲʃʒɪːˈ ]+\/|\[ɡweb\]/g) ?? [])
      .filter(span => /^\/\S|\[/.test(span) && !/ \/$/.test(span)).sort();
    assert.ok(ipa(en.body).length > 60);
    assert.deepEqual(ipa(en.body), ipa(zh.body));
    const expected = Array.from({ length: 10 }, (_, index) => index + 1);
    for (const [entry, question] of [[en, /\*\*Question (\d+)\.\*\*/g], [zh, /\*\*第 (\d+) 题\*\*/g]] as const) {
      const [exercises, answers] = entry.body.split("<details>");
      for (const section of [exercises, answers]) {
        assert.deepEqual([...section.matchAll(question)].map(match => Number(match[1])), expected);
      }
    }
  });

  it("states that no audio is included and labels both scripts", () => {
    assert.match(en.body, /This lesson includes no audio/);
    assert.match(zh.body, /本节没有附带音频/);
    assert.equal(en.body.match(/\*\*Audio production script/g)?.length, 2);
    assert.equal(zh.body.match(/\*\*音频制作脚本/g)?.length, 2);
  });

  it("uses no banned language or narrative dashes", () => {
    for (const entry of [en, zh]) {
      const text = [entry.data.description, entry.data.socialDescription, prose(entry.body)].join("\n");
      assert.doesNotMatch(text, banned);
      assert.doesNotMatch(text, /[—–]| - /);
    }
  });

  it("ships three readable outlined figures and a 1200 by 630 PNG per language", () => {
    for (const [entry, lang] of [[en, "en"], [zh, "zh"]] as const) {
      const figures = [...entry.body.matchAll(/<img src="([^"]+)" width="720" height="(\d+)" alt="[^"]+"/g)];
      assert.deepEqual(figures.map(match => match[1]),
        ["alphabet", "names", "spelling"].map(name => `${images}/${name}-${lang}.svg`));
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
