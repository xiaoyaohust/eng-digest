import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import { parse } from "yaml";
import { aiTopicName } from "../src/data/ai.ts";

const slug = "boosting-and-gradient-boosted-trees";
const imagePath = "/images/ai/boosting-gradient-boosted-trees";
const figures = ["parallel-vs-sequential", "stagewise-fit", "validation-curves"];
const titles = { en: "Boosting and Gradient Boosted Trees", zh: "Boosting 与梯度提升树" };

const load = (name: string, prefix = "") => {
  const source = readFileSync(new URL(`../src/content/${prefix}ai/${name}.md`, import.meta.url), "utf8");
  const [, header, body] = source.split(/^---$/m);
  return { source, metadata: parse(header), body, nodes: fromMarkdown(body).children };
};
const asset = (name: string) =>
  readFileSync(new URL(`../public${imagePath}/${name}`, import.meta.url));
const en = load(slug);
const zh = load(slug, "translations/");
const editions = [["en", en], ["zh", zh]] as const;

test("both titles and social cards follow the site's AI conventions and the bagging lesson", () => {
  const { metadata: previous } = load("bagging-and-random-forests");
  const { topic, order } = en.metadata;
  assert.equal(topic, "Decision Trees and Ensemble Learning");
  assert.equal(topic, previous.topic);
  assert.equal(aiTopicName(topic, "zh-CN"), "决策树与集成学习");
  assert.equal(order, previous.order + 1);
  assert.equal(zh.metadata.topic, undefined);
  for (const [locale, entry] of editions) {
    const { title, socialTitle, socialImage } = entry.metadata;
    assert.equal(title, titles[locale]);
    assert.equal(socialTitle, title);
    assert.ok(socialImage.alt.startsWith(title));
    assert.equal(socialImage.src, `${imagePath}/social-${locale}.png`);
    assert.deepEqual([socialImage.width, socialImage.height], [1200, 630]);
    const png = asset(`social-${locale}.png`);
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
});

test("the translation retains paragraph and figure positions, math, code, and table structure", () => {
  const structure = ({ nodes }: typeof en) => nodes.map(node => {
    if (node.type === "heading") return [node.type, node.depth];
    if (node.type === "list") {
      return [node.type, node.ordered, node.children.length, node.children.map(item => item.children.length)];
    }
    if (node.type === "code") return [node.type, node.lang];
    if (node.type === "html") return node.value.match(/src="([^"]+)-(en|zh)\.svg"/)?.[1] ?? node.type;
    return node.type;
  });
  const codes = ({ nodes }: typeof en, lang: string) => nodes.flatMap(node =>
    node.type === "code" && node.lang === lang ? [node.value] : [],
  );
  const tables = ({ body }: typeof en) =>
    [...body.matchAll(/(?:^\|.*\|\n)+/gm)].map(match =>
      match[0].trimEnd().split("\n").map(row => row.split("|").slice(1, -1).map(cell => cell.trim())),
    );
  assert.deepEqual(structure(zh), structure(en));
  assert.deepEqual(codes(zh, "math"), codes(en, "math"));
  assert.equal(codes(en, "math").length, 10);
  const stripComments = (code: string) => code.replace(/^ *#.*\n/gm, "");
  assert.deepEqual(codes(zh, "python").map(stripComments), codes(en, "python").map(stripComments));
  assert.equal(codes(en, "python").length, 1);
  const cells = tables(en);
  assert.equal(cells.length, 3);
  assert.deepEqual(tables(zh).map(table => table.map(row => row.length)), cells.map(table => table.map(row => row.length)));
  assert.deepEqual(tables(zh)[0], cells[0]);
  assert.deepEqual(tables(zh)[1].slice(2).map(row => row.slice(1)), cells[1].slice(2).map(row => row.slice(1)));
});

test("the worked example and the plotted validation minima agree with the manuscripts", () => {
  const hand = en.body.split("\n").filter(row => /^\| [1-6] \|/.test(row)).map(row =>
    row.split("|").slice(1, -1).map(cell => Number(cell.trim().replace("−", "-"))),
  );
  assert.equal(hand.length, 6);
  const squaredErrors = [0, 0, 0];
  for (const [x, y, f0, r1, f1, r2, f2] of hand) {
    assert.equal(r1, y - f0);
    assert.equal(f1, f0 + .5 * (x <= 2.5 ? -2 : 1));
    assert.equal(r2, y - f1);
    assert.equal(f2, f1 + .5 * (x <= 4.5 ? -.75 : 1.5));
    [f0, f1, f2].forEach((f, index) => squaredErrors[index] += (y - f) ** 2);
  }
  for (const [, entry] of editions) {
    for (const error of squaredErrors) assert.ok(entry.body.includes((error / hand.length).toFixed(4)));
  }

  const rows = en.body.split("\n").filter(row => row.includes("depth 3 |"));
  const measured = rows.map(row => {
    const [, model, round, , best, final] = row.split("|").map(cell => cell.trim());
    return [model.match(/ν = ([\d.]+)/)?.[1], round, best, final].join(" ");
  }).join(" · ");
  for (const [locale, entry] of editions) {
    const referenced = [...entry.body.matchAll(/src="[^"]+\/(.+)-(en|zh)\.svg"/g)];
    assert.deepEqual(referenced.map(match => match[1]), figures);
    assert.ok(referenced.every(match => match[2] === locale));
    for (const figure of figures) {
      const svg = asset(`${figure}-${locale}.svg`).toString();
      assert.doesNotMatch(svg, /<text\b/);
      assert.match(svg, /<path\b/);
      if (figure === "validation-curves") {
        assert.equal(svg.match(/<dc:description>(.*?)<\/dc:description>/)?.[1], measured);
      }
    }
  }
});

test("both manuscripts, captions, and figure labels pass the editorial wording checks", () => {
  const english = /\b(?:delv\w*\s+into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolution\w*|groundbreak\w*|game[- ]chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|road\s?maps?)\b|in this digital age|at the end of the day|think outside the box|conclusion\s*:|in short|the simplest mental model is|it['’]s worth noting|what['’]s important is|(?:isn['’]t|is not) about|,\s+not\b|[—–]\s*not\b/i;
  const chinese = /深入探讨|深入研究|钻研|赋能|真正|的确|确实|解锁|开启潜力|拥抱|颠覆|革命性|开创性|突破性|改变游戏规则|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论[：:]|简而言之|总而言之|总之|最简单的心智模型|值得注意|值得一提|重要的是|关键在于|(?:不是|并非)[^。]*(?:而是|才是)|而非|利用|提升|促进|推广|驾驭|杠杆|？/;
  const renderer = readFileSync(new URL(
    "../scripts/illustrations/boosting-gradient-boosted-trees/generate.py", import.meta.url,
  ), "utf8");
  for (const [locale, entry] of editions) {
    const labels = figures.flatMap(name =>
      [...asset(`${name}-${locale}.svg`).toString().matchAll(/<!--\s*([^]*?)\s*-->|<title>([^]*?)<\/title>/g)]
        .map(match => match[1] ?? match[2]),
    );
    const visibleText = [entry.source.replace(/https:\/\/[^)\s]+/g, ""), renderer, ...labels]
      .join("\n")
      .replaceAll("梯度提升", ""); // Established algorithm name and requested topic.
    assert.doesNotMatch(visibleText, english);
    assert.doesNotMatch(visibleText, chinese);
  }
});
