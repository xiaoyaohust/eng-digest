import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";
import { newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "ridge-regression-and-lasso";
const previous = "linear-regression-and-ordinary-least-squares";
const english = readFileSync(new URL(`../src/content/ai/${slug}.md`, import.meta.url), "utf8");
const chinese = readFileSync(new URL(`../src/content/translations/ai/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const blocks = (text: string, lang: string) => [...text.matchAll(new RegExp("~~~" + lang + "\\n([\\s\\S]*?)\\n~~~", "g"))].map(match => match[1]);
const withoutComments = (code: string) => code.split("\n")
  .map(line => line.replace(/\s+#.*$/, "").replace(/"""[^"]*"""/, '"""doc"""').trimEnd()).join("\n");
const figures = (text: string) => [...text.matchAll(/<img src="([^"]+)"[^>]*width="(\d+)" height="(\d+)"/g)].map(match => match.slice(1));
const prose = (text: string) => body(text).replace(/~~~[\s\S]*?~~~/g, "");

describe("bilingual ridge regression and lasso lesson", () => {
  it("joins the existing Regression and Classification Models topic after the least squares lesson", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.equal(en.title, "Ridge Regression and Lasso");
    assert.equal(zh.title, "岭回归与 Lasso");
    for (const title of [en.title, zh.title, en.socialTitle, zh.socialTitle]) assert.doesNotMatch(title, /^\s*\d+(\.\d+)*\s/);
    assert.equal(en.topic, "Regression and Classification Models");
    assert.equal(aiTopicName(en.topic, "zh-CN"), "回归与分类模型");
    assert.equal(aiTopicName(en.topic, "en"), "Regression and Classification Models");
    assert.equal(en.order, 27);
    assert.equal(en.lang, "en");
    assert.equal(en.draft, false);
    assert.ok(en.socialTitle.length < 65 && en.socialDescription.length < 145);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    const entries = [slug, previous].map(id => {
      const data = metadata(readFileSync(new URL(`../src/content/ai/${id}.md`, import.meta.url), "utf8"));
      return { id, data: { ...data, date: new Date(data.date) } };
    });
    assert.equal(entries[1].data.topic, en.topic);
    assert.equal(newestFirst(entries)[0].id, slug);
    assert.deepEqual(orderAIArticles(entries).map(entry => entry.id), [previous, slug]);
    assert.ok(english.includes(`/ai/${previous}/`) && chinese.includes(`/zh/ai/${previous}/`));
  });

  it("keeps headings, equations, code, output, tables, and figures aligned between languages", () => {
    const outline = (text: string) => body(text).split("\n").flatMap(line => {
      if (/^#{2,3} /.test(line)) return [line.match(/^#+/)![0]];
      if (line.startsWith("~~~")) return [line];
      if (line.startsWith('<div class="table-scroll"')) return ["table"];
      if (line.startsWith("<figure>")) return ["figure"];
      if (/^\d+\. /.test(line)) return ["item"];
      if (/^- /.test(line)) return ["bullet"];
      if (/^\| /.test(line)) return ["row"];
      return [];
    });
    assert.deepEqual(outline(chinese), outline(english));
    assert.equal(blocks(english, "math").length, 11);
    assert.deepEqual(blocks(chinese, "math"), blocks(english, "math"));
    assert.deepEqual(blocks(chinese, "text"), blocks(english, "text"));
    assert.equal(blocks(english, "python").length, 1);
    assert.equal(withoutComments(blocks(chinese, "python")[0]), withoutComments(blocks(english, "python")[0]));
    assert.match(blocks(chinese, "python")[0], /# 在折内重新拟合预处理/);
    const en = figures(english), zh = figures(chinese);
    assert.deepEqual(en.map(([src]) => src.split("/").at(-1)), ["constraint-geometry-en.svg", "shrinkage-functions-en.svg", "coefficient-paths-en.svg"]);
    assert.deepEqual(zh.map(([src, w, h]) => [src.replace(/-zh\.svg$/, ""), w, h]), en.map(([src, w, h]) => [src.replace(/-en\.svg$/, ""), w, h]));
    for (const [src, width, height] of [...en, ...zh]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`^<svg [^>]*width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="title"`));
      assert.match(svg, src.endsWith("-zh.svg") ? /xml:lang="zh-CN"/ : /xml:lang="en"/);
      assert.equal(/[\u3400-\u9fff]/.test(svg), src.endsWith("-zh.svg"));
      assert.doesNotMatch(svg, /\b\d+\.\d+\s+(Ridge|岭)/);
    }
    // The figure that follows each paragraph refers to the same figure number in both languages.
    const figureNumbers = (text: string, word: RegExp) => body(text).split("<figure>").slice(0, -1)
      .map(chunk => [...chunk.matchAll(word)].map(match => match[1]).at(-1));
    assert.deepEqual(figureNumbers(english, /Figure (\d)/g), ["1", "2", "3"]);
    assert.deepEqual(figureNumbers(chinese, /图 (\d)/g), ["1", "2", "3"]);
    assert.equal((english.match(/<figcaption>Figure \d\./g) ?? []).length, 3);
    assert.equal((chinese.match(/<figcaption>图 \d。/g) ?? []).length, 3);
    const refs = (text: string) => [...text.matchAll(/^- [^\n]*\]\((https:[^)]+)\)/gm)].map(match => match[1]);
    assert.equal(refs(english).length, 6);
    assert.deepEqual(refs(chinese), refs(english));
  });

  it("reports numbers that agree with the verified script output and the hand calculations", () => {
    const output = blocks(english, "text")[0];
    for (const line of ["hand example: ols [4. 1.] ridge [1.6 0.4] lasso [2.5 0. ]",
      "corr(temp_a, temp_b) = 0.977, cond(Z) = 16.2, lambda_max = 1504.4",
      "ols       0.00       -      165.6     818.2    45.90       20 |  -21.89  -16.33",
      "ridge     6.31   706.8      210.0     729.2    37.58       20 |  -16.28  -16.98",
      "lasso   125.89   507.7      298.4     521.9    38.48        8 |  -11.47  -25.19",
      "largest 0.946, smallest 0.063, df = 15.3", "inactive max 125.69 <= 125.89",
      "sun 200, people 794 | log channels 200", "temp_a 0.68, temp_b 0.95, wind 1.00, sun 0.82, people 1.00 | log channels 0.11 to 0.64 | one thermometer 0.37",
      "mean test MSE: ols 922.1, ridge 776.4, lasso 610.7", "lasso beats ridge in 1.00"])
      assert.ok(output.includes(line), line);
    const soft = (z: number, lambda: number) => Math.sign(z) * Math.max(Math.abs(z) - lambda, 0) + 0;
    // Hand example: orthonormal columns and lambda = 1.5.
    const rows = [[1, 1], [1, -1], [-1, 1], [-1, -1]], targets = [8, 6, 3, 3];
    const z = [0, 1].map(j => rows.reduce((sum, row, i) => sum + row[j] * targets[i] / 2, 0));
    assert.deepEqual(z, [4, 1]);
    assert.deepEqual(z.map(value => value / 2.5), [1.6, 0.4]);
    assert.deepEqual(z.map(value => soft(value, 1.5)), [2.5, 0]);
    // Exercises 1 and 2.
    assert.deepEqual([-3, 0.5, 2].map(value => value / 2), [-1.5, 0.25, 1]);
    assert.deepEqual([-3, 0.5, 2].map(value => soft(value, 1)), [-2, 0, 1]);
    assert.equal((273.15 * 40 / 50).toFixed(2), "218.52");
    assert.equal((273.15 - 218.52).toFixed(2), "54.63");
    // Expected-error floor: noise variance plus the uncertainty left by two thermometers.
    assert.equal(Math.round(400 + 81 / (1 / 25 + 2 / 0.49)), 420);
    for (const text of [english, chinese])
      for (const value of ["166 kWh²", "818 kWh²", "16.2", "165.6", "210.0", "298.4", "818.2", "729.2", "521.9", "0.946", "0.063", "15.3",
        "−16.28", "−16.98", "−11.47", "−25.19", "6.31", "125.89", "1,259", "68%", "11%", "64%", "37%", "922.1", "776.4", "610.7", "218.52", "54.63"])
        assert.ok(prose(text).includes(value), value);
  });

  it("uses one loss convention in the equations, the code, and the prose", () => {
    const equations = blocks(english, "math").join("\n");
    assert.ok(equations.includes("\\tfrac12\\lVert y-Xw\\rVert_2^2+\\tfrac{\\lambda}{2}\\lVert w\\rVert_2^2"));
    assert.ok(equations.includes("\\tfrac12\\lVert y-Xw\\rVert_2^2+\\lambda\\lVert w\\rVert_1"));
    assert.ok(blocks(english, "python")[0].includes("0.5 * ||y_c - Z w||^2 + lam * ||w||_1"));
    for (const text of [english, chinese]) assert.ok(prose(text).includes("`alpha = λ/n`"));
  });

  it("ends with four takeaways, three exercises, answer guidance, and a transition to logistic regression", () => {
    const section = (text: string, start: string, end: string) => text.split(start)[1].split(end)[0];
    assert.equal((section(english, "## Learning checks\n", "### Exercises").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(english, "### Exercises\n", "### Answer guidance").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(english, "### Answer guidance\n", "### References").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "## 学习检查\n", "### 练习").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(chinese, "### 练习\n", "### 参考解答").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "### 参考解答\n", "### 参考文献").match(/^\d+\./gm) ?? []).length, 3);
    assert.match(english.trimEnd().split("\n").at(-1)!, /The next section, \*Logistic Regression and Probability Prediction\*/);
    assert.match(chinese.trimEnd().split("\n").at(-1)!, /下一节《逻辑回归与概率预测》/);
  });

  it("keeps the main English prose near the requested length", () => {
    const main = prose(english).split("## Learning checks")[0]
      .replace(/<figure>[\s\S]*?<\/figure>/g, "").replace(/<div class="table-scroll"[\s\S]*?<\/div>/g, "").replace(/`[^`]*`/g, " ");
    const words = main.match(/[A-Za-z][\w'’-]*/g) ?? [];
    assert.ok(words.length >= 1200 && words.length <= 2100, `${words.length} words`);
  });

  it("avoids prohibited wording and contrast patterns in both languages", () => {
    assert.doesNotMatch(prose(english), /[\u3400-\u9fff]/);
    const svgText = ["constraint-geometry", "shrinkage-functions", "coefficient-paths"].flatMap(name => ["en", "zh"]
      .map(lang => readFileSync(new URL(`../public/images/ai/ridge-regression-lasso/${name}-${lang}.svg`, import.meta.url), "utf8")));
    for (const text of [prose(english), prose(chinese), ...svgText]) assert.doesNotMatch(text, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game-changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|In short|The simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|, not |—not /i);
    for (const text of [prose(chinese), ...svgText]) assert.doesNotMatch(text, /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/);
    assert.doesNotMatch(prose(english), /\?/);
  });
});
