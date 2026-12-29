import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fromMarkdown } from "mdast-util-from-markdown";
import { parse } from "yaml";
import { aiTopicName } from "../src/data/ai.ts";

const slug = "feature-importance-and-its-interpretive-limits";
const images = "/images/ai/feature-importance-limits";
const figures = ["importance-mechanisms", "numpy-results", "interpretive-boundaries"];

function load(name: string, prefix = "") {
  const source = readFileSync(new URL(`../src/content/${prefix}ai/${name}.md`, import.meta.url), "utf8");
  const [, header, body] = source.split(/^---$/m);
  return { source, metadata: parse(header), body, nodes: fromMarkdown(body).children };
}

function asset(name: string) {
  return readFileSync(new URL(`../public${images}/${name}`, import.meta.url));
}

const en = load(slug);
const zh = load(slug, "translations/");
const editions = [
  { locale: "en", entry: en, title: "Feature Importance and Its Interpretive Limits" },
  { locale: "zh", entry: zh, title: "特征重要性及其解释限制" },
] as const;

test("the lesson follows the framework lesson in the existing topic and has localized social cards", () => {
  const previous = load("core-ideas-behind-modern-gradient-boosting-frameworks").metadata;
  assert.equal(en.metadata.topic, "Decision Trees and Ensemble Learning");
  assert.equal(en.metadata.topic, previous.topic);
  assert.equal(aiTopicName(en.metadata.topic, "zh-CN"), "决策树与集成学习");
  assert.equal(en.metadata.order, previous.order + 1);
  assert.equal(zh.metadata.topic, undefined);
  for (const { entry, locale, title } of editions) {
    const { socialImage } = entry.metadata;
    assert.equal(entry.metadata.title, title);
    assert.equal(entry.metadata.socialTitle, title);
    assert.ok(socialImage.alt.startsWith(title));
    assert.equal(socialImage.src, `${images}/social-${locale}.png`);
    assert.deepEqual([socialImage.width, socialImage.height], [1200, 630]);
    const png = asset(`social-${locale}.png`);
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  }
});

test("the editions align paragraphs, tables, code, formulas, and localized figure placement", () => {
  function structure({ nodes }: typeof en) {
    return nodes.map(node => {
      if (node.type === "heading") return [node.type, node.depth];
      if (node.type === "list") return [node.type, node.ordered, node.children.length];
      if (node.type === "code") {
        const logic = node.lang === "python" ? node.value.replace(/^\s*#.*$/gm, "") : node.value;
        return [node.type, node.lang, logic];
      }
      if (node.type === "html") {
        return node.value.match(/src="([^"]+)-(en|zh)\.svg"/)?.[1] ?? node.type;
      }
      return node.type;
    });
  }

  function tables({ body }: typeof en) {
    return [...body.matchAll(/(?:^\|.*\|\n)+/gm)].map(([table]) =>
      table.trimEnd().split("\n").map(row => row.split("|").slice(1, -1).map(cell => cell.trim())),
    );
  }

  assert.deepEqual(structure(zh), structure(en));
  const enTables = tables(en);
  const zhTables = tables(zh);
  assert.equal(enTables.length, 3);
  assert.deepEqual(zhTables.map(table => table.map(row => row.length)), enTables.map(table => table.map(row => row.length)));
  assert.deepEqual(zhTables[0].slice(2), enTables[0].slice(2));
  const measured = enTables[1].slice(2).map(row => row.slice(1));
  assert.deepEqual(zhTables[1].slice(2).map(row => row.slice(1)), measured);

  for (const { locale, entry } of editions) {
    const refs = [...entry.body.matchAll(/src="[^"]+\/([^"/]+)-(en|zh)\.svg"/g)];
    assert.deepEqual(refs.map(match => match[1]), figures);
    assert.ok(refs.every(match => match[2] === locale));
    for (const figure of figures) {
      const svg = asset(`${figure}-${locale}.svg`).toString();
      assert.doesNotMatch(svg, /<text\b/);
      assert.match(svg, /<path\b/);
    }
    const svg = asset(`numpy-results-${locale}.svg`).toString();
    const output = svg.match(/<dc:description>([^<]+)<\/dc:description>/)?.[1].split("\n");
    assert.ok(output);
    assert.equal(output[0], "correlation 0.9515");
    assert.equal(output[1], "baseline 14.1324");
    assert.deepEqual(output.slice(2).map(row => row.split(/\s+/).slice(1).map(token => token === "-" ? "—" : token)), measured);
  }
});

test("prose, captions, and illustration labels meet the editorial wording requirements", () => {
  const bannedEnglish = /\b(?:delv\w*\s+into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolution\w*|groundbreak\w*|game[- ]chang\w*|robust\w*|landscapes?|paradigms?|ecosystems?|journ(?:ey|ies)\w*|road[- ]?maps?)\b|in this digital age|at the end of the day|think outside the box|conclusion\s*:|\bin short\b|the simplest mental model is|it['’]s worth noting|what['’]s important is|(?:isn['’]t|is not) about|,\s+not\b|[—–]\s*not\b|\?\s*\n/i;
  const bannedChinese = /深入探讨|深入研究|钻研|赋能|真正|的确|确实|解锁|开启潜力|拥抱|颠覆|革命性|开创性|突破性|改变游戏规则|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论[：:]|简而言之|总而言之|总之|最简单的心智模型|值得注意|值得一提|重要的是|关键在于|(?:不是|并非)[^。]*(?:而是|才是)|而非|利用|提升|促进|推广|驾驭|杠杆|？/;
  const renderer = readFileSync(new URL(
    "../scripts/illustrations/feature-importance-limits/generate.py", import.meta.url,
  ), "utf8");
  for (const { entry, locale } of editions) {
    const labels = figures.flatMap(figure =>
      [...asset(`${figure}-${locale}.svg`).toString().matchAll(/<!--\s*([^]*?)\s*-->|<title>([^]*?)<\/title>/g)]
        .map(match => match[1] ?? match[2]),
    );
    const visible = [entry.source.replace(/https?:\/\/[^)\s]+/g, ""), ...labels, renderer].join("\n")
      .replaceAll("梯度提升", "");
    for (const banned of [bannedEnglish, bannedChinese]) {
      assert.equal(visible.match(banned)?.[0], undefined, `Prohibited wording in the ${locale} edition`);
    }
  }
});
