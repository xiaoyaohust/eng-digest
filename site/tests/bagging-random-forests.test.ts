import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import { parse } from "yaml";
import { aiTopicName } from "../src/data/ai.ts";

const slug = "bagging-and-random-forests";
const images = "/images/ai/bagging-random-forests";
const figures = ["variance-floor", "bagging-vs-forest", "measured-errors"];
const titles = {
  en: "Bagging and Random Forests",
  zh: "Bagging 与随机森林",
};
const load = (name: string, prefix = "") => {
  const source = readFileSync(new URL(`../src/content/${prefix}ai/${name}.md`, import.meta.url), "utf8");
  const [, header, body] = source.split(/^---$/m);
  return { source, metadata: parse(header), body, nodes: fromMarkdown(body).children };
};
const asset = (file: string) =>
  readFileSync(new URL(`../public${images}/${file}`, import.meta.url));
const en = load(slug);
const zh = load(slug, "translations/");

test("both editions use chapter-number-free titles and follow the pruning lesson", () => {
  const { metadata: previous } = load("pruning-complexity-and-overfitting");
  assert.equal(en.metadata.topic, "Decision Trees and Ensemble Learning");
  assert.equal(aiTopicName(en.metadata.topic, "zh-CN"), "决策树与集成学习");
  assert.equal(en.metadata.topic, previous.topic);
  assert.equal(en.metadata.order, previous.order + 1);
  assert.equal(zh.metadata.topic, undefined);
  for (const [locale, entry] of [["en", en], ["zh", zh]] as const) {
    const { title, socialTitle, socialImage } = entry.metadata;
    assert.equal(title, titles[locale]);
    assert.doesNotMatch(title, /\d/);
    assert.equal(socialTitle, title);
    assert.ok(socialImage.alt.startsWith(title));
    assert.equal(socialImage.src, `${images}/social-${locale}.png`);
    const png = asset(`social-${locale}.png`);
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
    assert.deepEqual([socialImage.width, socialImage.height], [1200, 630]);
  }
});

test("the translation preserves the manuscript structure, mathematics, and experiment", () => {
  const structure = ({ nodes }: typeof en) => nodes.map(node => {
    if (node.type === "heading") return [node.type, node.depth];
    if (node.type === "list") return [node.type, node.ordered, node.children.length];
    if (node.type === "code") return [node.type, node.lang];
    if (node.type === "html") return node.value.match(/src="([^"]+)-(en|zh)\.svg"/)?.[1];
    return node.type;
  });
  const blocks = ({ nodes }: typeof en, lang: string) => nodes.flatMap(node =>
    node.type === "code" && node.lang === lang ? [node.value] : [],
  );
  const tableShapes = ({ body }: typeof en) =>
    [...body.matchAll(/(?:^\|.*\|\n)+/gm)].map(match =>
      match[0].trimEnd().split("\n").map(row => row.split("|").length - 2),
    );
  assert.deepEqual(structure(zh), structure(en));
  assert.deepEqual(tableShapes(zh), tableShapes(en));
  assert.equal(tableShapes(en).length, 4);
  assert.deepEqual(blocks(zh, "math"), blocks(en, "math"));
  assert.equal(blocks(en, "math").length, 4);
  assert.deepEqual(blocks(zh, "text"), blocks(en, "text"));
  const stripComments = (source: string) => source.replace(/ *#.*$/gm, "").trim();
  assert.deepEqual(blocks(zh, "python").map(stripComments), blocks(en, "python").map(stripComments));
  assert.equal(blocks(en, "python").length, 1);
});

test("all bilingual figures use outlined labels and match the recorded experiment", () => {
  const output = en.nodes.find(node => node.type === "code" && node.lang === "text");
  assert.ok(output?.type === "code");
  const lines = output.value.split("\n");
  const rows = (heading: string, count: number) => {
    const start = lines.findIndex(line => line.trim().startsWith(heading));
    assert.ok(start >= 0, heading);
    return lines.slice(start + 1, start + 1 + count).map(line => line.trim().split(/\s+/));
  };
  const single = output.value.match(/Single tree test MSE (\S+)/)?.[1];
  assert.ok(single);
  const sizes = rows("m  root", 5);
  const [bagOob, bagTest, forestOob, forestTest] = rows("B bag OOB", 6).at(-1)!.slice(1);
  const correlations = sizes.map(row => row[2]);
  assert.deepEqual([...correlations].sort(), correlations);
  // The two printed tables describe the same ensembles at 100 trees.
  assert.deepEqual(sizes.find(row => row[0] === "18")!.slice(-2), [bagOob, bagTest]);
  assert.deepEqual(sizes.find(row => row[0] === "6")!.slice(-2), [forestOob, forestTest]);
  const recorded = {
    "variance-floor": ["0.7015", "0.2538"],
    "bagging-vs-forest": ["112455/36", "123556/4", "122446/35"],
    "measured-errors": [single, bagTest, bagOob, forestTest, forestOob, ...correlations],
  };
  for (const locale of ["en", "zh"]) {
    for (const name of figures) {
      const svg = asset(`${name}-${locale}.svg`).toString();
      assert.doesNotMatch(svg, /<text\b/);
      assert.match(svg, /<path\b/);
      const description = svg.match(/<dc:description>([^]*?)<\/dc:description>/)?.[1];
      assert.equal(description, recorded[name as keyof typeof recorded].join(" · "), `${name}-${locale}`);
    }
  }
  for (const { body } of [en, zh]) {
    const prose = body.replace(/^~~~[^]*?^~~~$/gm, "");
    for (const value of [...recorded["variance-floor"], single, bagTest, forestTest, "4.979", "2.121", "17.40", "23.99"]) {
      assert.ok(prose.includes(value), value);
    }
  }
});

test("the variance table and out-of-bag table agree with their definitions", () => {
  const cells = (body: string, start: string) =>
    body.split("\n").filter(line => line.startsWith(start)).map(line => line.split("|").slice(1, -1).map(cell => cell.trim()));
  for (const { body } of [en, zh]) {
    for (const [rho, row] of [[0.7, cells(body, "| `ρ = 0.7`")[0]], [0.25, cells(body, "| `ρ = 0.25`")[0]]] as const) {
      [1, 10, 50, 200, Infinity].forEach((trees, index) => {
        assert.ok(Math.abs(rho + (1 - rho) / trees - Number(row[index + 1])) < 5.1e-5, `${rho} at ${trees}`);
      });
    }
    const numbered = body.split("\n").filter(line => /^\| [1-6] \|/.test(line)).map(line => line.split("|").slice(1, -1).map(cell => cell.trim()));
    const trees = numbered.filter(row => row.length === 5);
    const packs = numbered.filter(row => row.length === 6);
    assert.deepEqual([trees.length, packs.length], [5, 6]);
    const errors: number[] = [];
    for (const [pack, temperature, loss, listed, prediction, error] of packs) {
      const outside = trees.filter(([, drawn]) => !drawn.split(", ").includes(pack));
      if (!outside.length) {
        assert.ok(["none", "无"].includes(listed));
        continue;
      }
      assert.equal(listed, outside.map(([tree]) => tree).join(", "));
      const mean = outside.reduce((sum, [, , cut, left, right]) =>
        sum + Number(Number(temperature) <= Number(cut) ? left : right), 0) / outside.length;
      assert.ok(Math.abs(mean - Number(prediction)) < 1e-3, `Pack ${pack}`);
      assert.ok(Math.abs((mean - Number(loss)) ** 2 - Number(error)) < 5e-3, `Pack ${pack}`);
      errors.push(Number(error));
    }
    assert.equal((errors.reduce((sum, error) => sum + error, 0) / errors.length).toFixed(3), "4.979");
  }
});

test("the manuscripts and all visible figure labels pass the editorial wording checks", () => {
  const english = /\b(?:delv\w*\s+into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolution\w*|groundbreak\w*|game[- ]chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|road\s?maps?)\b|in this digital age|at the end of the day|think outside the box|conclusion\s*:|in short|the simplest mental model is|it['’]s worth noting|what['’]s important is|(?:isn['’]t|is not) about|,\s+not\b|[—–]\s*not\b/i;
  const chinese = /深入探讨|深入研究|赋能|真正|确实|解锁|拥抱|颠覆|革命性|开创性|改变游戏规则|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论[：:]|简而言之|总之|最简单的心智模型|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/;
  for (const [locale, entry] of [["en", en], ["zh", zh]] as const) {
    const text = [
      entry.source.replace(/https:\/\/[^)\s]+/g, ""),
      ...figures.map(name => {
        const svg = asset(`${name}-${locale}.svg`).toString();
        return [...svg.matchAll(/<!--\s*([^]*?)\s*-->|<title>([^]*?)<\/title>|<dc:description>([^]*?)<\/dc:description>/g)]
          .map(match => match[1] ?? match[2] ?? match[3])
          .join("\n");
      }),
    ].join("\n").replaceAll("梯度提升树", ""); // The established Chinese name of the next topic.
    assert.equal(text.match(english)?.[0], undefined, `English wording in ${locale}`);
    assert.equal(text.match(chinese)?.[0], undefined, `Chinese wording in ${locale}`);
  }
});
