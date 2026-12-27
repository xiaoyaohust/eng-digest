import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import { parse } from "yaml";

const slug = "support-vector-machines-and-kernel-methods";
const article = (prefix = "", id = slug) =>
  readFileSync(new URL(`../src/content/${prefix}ai/${id}.md`, import.meta.url), "utf8");
const asset = (file: string) =>
  readFileSync(new URL(`../public/images/ai/svm-kernel-methods/${file}`, import.meta.url));
const split = (source: string) => source.split(/^---$/m);
const [, enMeta, enBody] = split(article());
const [, zhMeta, zhBody] = split(article("translations/"));
const en = fromMarkdown(enBody).children;
const zh = fromMarkdown(zhBody).children;
const codeBlocks = (nodes: typeof en, language: string) =>
  nodes.flatMap(node => node.type === "code" && node.lang === language ? [node.value] : []);

test("SVM joins the published regression sequence and has two chapter-number-free cards", () => {
  const english = parse(enMeta);
  const chinese = parse(zhMeta);
  const previous = parse(split(article("", "multiclass-classification-and-class-imbalance"))[1]);
  assert.equal(english.topic, previous.topic);
  assert.equal(english.order, previous.order + 1);
  for (const [entry, lang, title] of [
    [english, "en", "Support Vector Machines and Kernel Methods"],
    [chinese, "zh", "支持向量机与核方法"],
  ] as const) {
    assert.equal(entry.title, title);
    assert.equal(entry.socialTitle, title);
    assert.match(entry.socialImage.alt, new RegExp(`^${title}`));
    assert.equal(entry.socialImage.src, `/images/ai/svm-kernel-methods/social-${lang}.png`);
    const image = asset(`social-${lang}.png`);
    assert.deepEqual([image.readUInt32BE(16), image.readUInt32BE(20)], [1200, 630]);
    assert.deepEqual([entry.socialImage.width, entry.socialImage.height], [1200, 630]);
  }
});

test("SVM translations keep prose, equations, figures, and experiment code in corresponding positions", () => {
  const structure = (nodes: typeof en) => nodes.map(node => {
    switch (node.type) {
      case "html":
        return node.value.match(/src="([^"]+)-(en|zh)\.svg"/)?.[1] ?? "html";
      case "code":
        return `code:${node.lang}`;
      case "heading":
        return `heading:${node.depth}`;
      case "list":
        return `list:${node.ordered}:${node.children.length}`;
      default:
        return node.type;
    }
  });
  assert.deepEqual(structure(zh), structure(en));
  assert.deepEqual(codeBlocks(zh, "math"), codeBlocks(en, "math"));
  assert.equal(codeBlocks(en, "math").length, 10);
  const stripComments = (code: string) => code.replace(/ *#.*$/gm, "").trim();
  assert.equal(stripComments(codeBlocks(zh, "python")[0]), stripComments(codeBlocks(en, "python")[0]));
  assert.deepEqual(codeBlocks(zh, "text"), codeBlocks(en, "text"));
});

test("measured SVG values and language labels match the recorded experiment", () => {
  const output = codeBlocks(en, "text")[0];
  const rows = output.split("\n").slice(2, 7).map(line => line.trim().split(/\s+/).slice(-3));
  assert.equal(rows.length, 5);
  for (const lang of ["en", "zh"]) {
    const chart = asset(`ring-experiment-${lang}.svg`).toString();
    const values = [...chart.matchAll(/aria-label="(\d+\.\d+%|\d+\/\d+|—)"/g)].map(match => match[1]);
    assert.deepEqual(values, rows.flat());
  }
});

test("both SVM manuscripts and figure labels pass the editorial wording checks", () => {
  const english = /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolution\w*|groundbreak\w*|game[- ]changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|conclusion:|in short|the simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|,\s+not\b|[—–]\s*not\b/i;
  const chinese = /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/;
  for (const [lang, source] of [["en", article()], ["zh", article("translations/")]]) {
    const figures = ["margin-and-slack", "feature-map", "ring-experiment"]
      .map(name => asset(`${name}-${lang}.svg`).toString());
    for (const text of [source.replace(/https:\/\/[^)\s]+/g, ""), ...figures]) {
      assert.equal(text.match(english)?.[0], undefined, `English wording in ${lang}`);
      assert.equal(text.match(chinese)?.[0], undefined, `Chinese wording in ${lang}`);
    }
  }
});
