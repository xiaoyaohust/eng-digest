import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { inReadingOrder, newestFirst } from "../src/lib/contentOrdering.ts";
import { personalArticleHref, personalCategories } from "../src/data/personal.ts";

const slug = "training-listening-speaking-reading-writing-together";
const previous = "main-difficulties-for-chinese-speakers";
const first = "where-spanish-is-spoken-and-regional-differences";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/personal/${slug}.md`);
const zh = read(`../src/content/translations/personal/${slug}.md`);
const metadata = (text: string) => parse(text.split("---\n")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
// Narrative prose only: drop code blocks, link targets, markup, table rules, and list markers.
const prose = (text: string) => body(text)
  .replace(/```[\s\S]*?```/g, "")
  .replace(/\]\([^)]*\)/g, "]")
  .replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "")
  .replace(/^- /gm, "");
const section = (text: string, from: string, to: string) => body(text).split(`## ${from}\n`)[1].split(`\n## ${to}`)[0];

describe("Spanish from Zero to Advanced, section 1.3", () => {
  it("follows section 1.2 in the same column and chapter", () => {
    const data = metadata(en);
    assert.equal(data.category, "spanish");
    assert.equal(personalCategories.spanish.name, "Spanish Learning");
    const entries = newestFirst([slug, first, previous].map(id => {
      const { title, date, topic } = metadata(read(`../src/content/personal/${id}.md`));
      assert.equal(topic, "Part 1, Chapter 1: Getting to Know Spanish and Planning Your Study");
      return { id, data: { title, date: new Date(date) } };
    }));
    assert.deepEqual(entries.map(entry => entry.id), [slug, previous, first], "previous and next links follow the book");
    assert.deepEqual(inReadingOrder(entries).map(entry => entry.id), [first, previous, slug]);
    assert.equal(data.title, "1.3 How to Train Listening, Speaking, Reading, and Writing Together");
    assert.equal(metadata(zh).title, "1.3 听说读写如何同步训练");
    assert.deepEqual([data.lang, metadata(zh).lang, data.draft, metadata(zh).draft], ["en", "zh-CN", false, false]);
    assert.doesNotMatch(data.title + data.description, /[\u3400-\u9fff]/);
    assert.equal(personalArticleHref({ id: slug, data }), `/personal/spanish/${slug}/`);
    // Section 1.2 announces this section and links to it; this section links back to both.
    for (const [text, folder, prefix] of [[en, "personal", ""], [zh, "translations/personal", "/zh"]]) {
      assert.ok(read(`../src/content/${folder}/${previous}.md`).includes(`](${prefix}/personal/spanish/${slug}/)`));
      for (const id of [previous, first]) assert.ok(text.includes(`](${prefix}/personal/spanish/${id}/)`));
    }
  });

  it("keeps the nine modules in order with a core lesson of textbook length", () => {
    const headings = (text: string) => [...body(text).matchAll(/^## (.+)$/gm)].map(match => match[1]);
    assert.deepEqual(headings(zh), ["本节学完能做什么", "一个真实使用场景", "核心讲解", "示范与迁移", "中文母语者容易碰到的问题", "练习与实际任务", "参考答案与解析", "本节小结与复习"]);
    assert.deepEqual(headings(en), ["What you will be able to do", "A real situation", "Core lesson", "Worked example and transfer", "Common difficulties for Chinese speakers", "Exercises and a practical task", "Answers and explanations", "Summary and review"]);
    const core = section(zh, "核心讲解", "示范与迁移").split("### 生词与搭配")[0].replace(/<figure>[\s\S]*?<\/figure>|\]\([^)]*\)|^\|.*$/gm, "");
    const characters = (core.match(/[\u3400-\u9fff]/g) ?? []).length;
    assert.ok(characters >= 1800 && characters <= 3000, `core lesson length ${characters}`);
    assert.equal((section(zh, "本节学完能做什么", "一个真实使用场景").match(/^- /gm) ?? []).length, 4);
    const vocabulary = body(zh).split("### 生词与搭配")[1].split("\n## ")[0];
    assert.equal((vocabulary.match(/^\| \*/gm) ?? []).length, 14);
  });

  it("aligns both languages block by block, including Spanish, phonetics, marked scripts, and sources", () => {
    const outline = (text: string) => body(text).trim().split(/\n\s*\n/).map(block => {
      const lines = block.split("\n").length;
      const kind = [["### ", "subheading"], ["## ", "heading"], ["<figure", "figure"], ["<details", "details"], ["</details", "end"], ["|", "table"], ["```", "code"], [">", "quote"], ["- ", "list"], ["1. ", "steps"]].find(([start]) => block.startsWith(start));
      return kind ? `${kind[1]}:${lines}` : "paragraph";
    });
    assert.deepEqual(outline(en), outline(zh));
    const spanish = (text: string) => [...body(text).matchAll(/(?<!\*)\*([^*\n]+)\*(?!\*)/g)].map(match => match[1].toLowerCase().replace(/[.?]$/, "")).filter(item => !/ortografía|common european|spanish|preparing/.test(item)).sort();
    assert.deepEqual(spanish(en), spanish(zh));
    assert.ok(spanish(zh).length > 100);
    const phonetics = (text: string) => prose(text).match(/\/[^/\s]*ˈ[^/\s]*\//g);
    assert.deepEqual(phonetics(en), phonetics(zh));
    assert.ok(phonetics(zh)!.length > 10);
    const marked = (text: string) => body(text).split("\n").filter(line => line.includes("‿"));
    assert.deepEqual(marked(en), marked(zh));
    const links = (text: string) => [...text.matchAll(/\]\((https[^)]+)\)/g)].map(match => match[1]);
    assert.deepEqual(links(en), links(zh));
    assert.equal(links(en).length, 4);
  });

  it("divides the session into exactly 20 minutes and keeps all four steps", () => {
    for (const [text, unit] of [[en, "minutes?"], [zh, "分钟"]]) {
      const minutes = [...body(text).matchAll(new RegExp(`^\\| (\\d+) ${unit} \\|`, "gm"))].map(match => Number(match[1]));
      assert.deepEqual(minutes, [5, 6, 4, 4, 1]);
      assert.equal(minutes.reduce((sum, value) => sum + value, 0), 20);
    }
    for (const step of ["第一步，听辨", "第二步，跟读开口", "第三步，认读标注", "第四步，抄写与替换改写"]) assert.ok(zh.includes(`**${step}。**`), step);
    assert.equal((zh.match(/检查点：/g) ?? []).length, (en.match(/Checkpoint: /g) ?? []).length);
  });

  it("labels its scripts and never claims to ship audio", () => {
    assert.equal(zh.split("```text\n音频制作脚本\n").length, 3);
    assert.equal(en.split("```text\nAudio production script\n").length, 3);
    assert.ok(zh.includes("本节没有附带音频") && en.includes("This section has no audio attached"));
    assert.ok(zh.includes("不算听力测评") && en.includes("does not count as a listening test"));
    assert.doesNotMatch(en + zh, /<audio|\.mp3/);
    // No invented effect sizes, studies, or exam claims in a study methods section.
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /\d\s*%|百分之|研究表明|研究发现|studies show|research shows|DELE|SIELE/i);
  });

  it("pairs twelve questions with twelve answers and never leaks an answer early", () => {
    for (const [text, exercises, answers, summary, label] of [
      [en, "Exercises and a practical task", "Answers and explanations", "Summary and review", /^\*\*Question (\d+)/gm],
      [zh, "练习与实际任务", "参考答案与解析", "本节小结与复习", /^\*\*第 (\d+) 题/gm],
    ] as const) {
      const numbers = (part: string) => [...part.matchAll(label)].map(match => Number(match[1]));
      const expected = Array.from({ length: 12 }, (_, index) => index + 1);
      const questions = section(text, exercises, answers);
      const solutions = section(text, answers, summary);
      assert.deepEqual(numbers(questions), expected);
      assert.deepEqual(numbers(solutions), expected);
      assert.doesNotMatch(questions, /Hola, buenas tardes|boTElla|DÓNde|¿Cómo te llamas|¿Qué va a tomar/);
      assert.ok(solutions.trim().startsWith("<details>") && solutions.trim().endsWith("</details>"));
    }
    for (const label of ["情境", "目的", "产出", "成功标准"]) assert.ok(zh.includes(`- **${label}：**`), label);
    for (const label of ["Situation", "Purpose", "Product", "Success criteria"]) assert.ok(en.includes(`- **${label}:**`), label);
    for (const label of ["内容完成度", "组织", "语言准确性", "表达得体性"]) assert.equal(zh.split(`- ${label}：`).length, 4, label);
    const pitfalls = section(zh, "中文母语者容易碰到的问题", "练习与实际任务").split(/^### /m).slice(1);
    assert.equal(pitfalls.length, 5);
    for (const item of pitfalls) assert.match(item, /(?:做法|表达)：\*\*[\s\S]*修正：\*\*[\s\S]*原因：\*\*[\s\S]*适用语境：\*\*/);
  });

  it("ships three bilingual outlined figures and two 1200x630 share cards", () => {
    const figures = (text: string, lang: string) => [...text.matchAll(/<img src="(\/images\/personal\/spanish-four-skills\/([a-z]+)-(en|zh)\.svg)" width="(\d+)" height="(\d+)"/g)]
      .map(match => { assert.equal(match[3], lang); return [match[2], match[4], match[5], match[1]]; });
    const enFigures = figures(en, "en");
    const zhFigures = figures(zh, "zh");
    assert.deepEqual(enFigures.map(figure => figure[0]), ["gaps", "loop", "session"]);
    assert.deepEqual(enFigures.map(figure => figure.slice(0, 3)), zhFigures.map(figure => figure.slice(0, 3)));
    for (const [, width, height, src] of [...enFigures, ...zhFigures]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"`));
      assert.match(svg, /<title>[^<]+<\/title><desc>[^<]+<\/desc>/);
      assert.doesNotMatch(svg, /<text/);
    }
    for (const [text, lang] of [[en, "en"], [zh, "zh"]]) {
      const image = metadata(text).socialImage;
      assert.equal(image.src, `/images/personal/spanish-four-skills/social-${lang}.png`);
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([image.width, image.height, png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630, 1200, 630]);
    }
    for (const file of ["README.md", "generate.py", "social-cards.mjs"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/spanish-four-skills/${file}`, import.meta.url)), file);
  });

  it("keeps narrative prose free of dashes, banned words, and sound imitation in Chinese characters", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text) + metadata(text).description + metadata(text).socialDescription, /[—–‑―]|--| - /);
    assert.doesNotMatch(prose(en), /\w-\w/);
    assert.doesNotMatch(prose(en) + metadata(en).description, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioniz\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|nowhere near|pretty much|fine|noticeably|a lot|lever|north star|move the needle|double down|tl;dr|bottom line|in short|short version)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|The simplest mental model is|it['’]s worth noting|what['’]s important is|\bisn['’]t about\b/i);
    assert.doesNotMatch(prose(zh) + metadata(zh).description, /深入探讨|简而言之|总而言之|综上所述|总之|归根结底|值得注意的是|真正|不是[^。]*而是|赋能|抓手|杠杆|北极星|生态|范式|旅程|路线图|谐音|读作“/);
  });
});
