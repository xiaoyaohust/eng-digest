import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import { parse } from "yaml";
import { aiTopicName } from "../src/data/ai.ts";

const slug = "pruning-complexity-and-overfitting";
const images = "/images/ai/pruning-complexity-overfitting";
const figures = ["complexity-curve", "weakest-link", "cv-one-se"];
const titles = {
  en: "Pruning, Complexity, and Overfitting",
  zh: "剪枝、复杂度与过拟合",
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

test("both editions use chapter-number-free titles and follow the partitioning lesson", () => {
  const { metadata: previous } = load("how-decision-trees-partition-data");
  assert.equal(en.metadata.topic, "Decision Trees and Ensemble Learning");
  assert.equal(aiTopicName(en.metadata.topic, "zh-CN"), "决策树与集成学习");
  assert.equal(en.metadata.topic, previous.topic);
  assert.equal(en.metadata.order, previous.order + 1);
  assert.equal(zh.metadata.topic, undefined);
  for (const [locale, entry] of [["en", en], ["zh", zh]] as const) {
    const { title, socialTitle, socialImage } = entry.metadata;
    assert.equal(title, titles[locale]);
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
  assert.equal(tableShapes(en).length, 3);
  assert.deepEqual(blocks(zh, "math"), blocks(en, "math"));
  assert.equal(blocks(en, "math").length, 8);
  assert.deepEqual(blocks(zh, "text"), blocks(en, "text"));
  const stripComments = (source: string) => source.replace(/ *#.*$/gm, "").trim();
  assert.deepEqual(blocks(zh, "python").map(stripComments), blocks(en, "python").map(stripComments));
  assert.equal(blocks(en, "python").length, 1);
});

test("all bilingual figures use outlined labels and match the recorded experiment", () => {
  const output = en.nodes.find(node => node.type === "code" && node.lang === "text");
  assert.ok(output?.type === "code");
  const [example, single] = output.value.split("\n\n");
  const capture = (pattern: RegExp) => {
    const match = output.value.match(pattern);
    assert.ok(match, String(pattern));
    return match.slice(1);
  };
  const score = (name: string) => {
    const row = single.split("\n").find(line => line.startsWith(name));
    assert.ok(row, name);
    const [leaves, , cv, test] = row.slice(12).trim().split(/\s+/);
    return { leaves, cv, test };
  };
  const minimum = score("CCP minimum");
  const simple = score("CCP 1-SE");
  const [alphaMinimum, alphaSimple] = capture(/alpha minimum (\S+), alpha 1-SE (\S+)/);
  const [lowest, error] = capture(/minimum CV (\S+) with SE (\S+)/);
  assert.equal(minimum.cv, lowest);
  assert.ok(Number(simple.cv) <= Number(lowest) + Number(error));
  const recorded = {
    "complexity-curve": [simple.leaves, simple.test, score("Full tree").test],
    "weakest-link": ["t3 0.4", "t4 0.9", "t2 1.2"],
    "cv-one-se": [minimum.cv, alphaMinimum, simple.cv, alphaSimple],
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
  const path = example.split("\n").slice(1, 6).map(row => row.trim().split(/\s+/).map(Number));
  assert.deepEqual(path.map(([alpha]) => alpha), [0, 0.4, 0.9, 1.2, 13.5]);
  // The direct check in the text evaluates R(T) + α|T| at α = 1 for every tree.
  assert.deepEqual(path.map(([, leaves, risk]) => (leaves + risk).toFixed(1)), ["6.0", "5.4", "5.3", "5.5", "18.0"]);
  const prose = en.body.replace(/^~~~[^]*?^~~~$/gm, "");
  for (const [, value] of output.value.matchAll(/^(?:CCP|Depth limit).*?(\d+\.\d{3})$/gm)) {
    if (value !== score("Depth limit").test) assert.ok(prose.includes(value), value);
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
    ].join("\n");
    assert.equal(text.match(english)?.[0], undefined, `English wording in ${locale}`);
    assert.equal(text.match(chinese)?.[0], undefined, `Chinese wording in ${locale}`);
  }
});
