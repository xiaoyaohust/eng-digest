import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";
import { newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "linear-regression-and-ordinary-least-squares";
const previous = "complete-learning-pipeline-from-scratch";
const english = readFileSync(new URL(`../src/content/ai/${slug}.md`, import.meta.url), "utf8");
const chinese = readFileSync(new URL(`../src/content/translations/ai/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const blocks = (text: string, lang: string) => [...text.matchAll(new RegExp("~~~" + lang + "\\n([\\s\\S]*?)\\n~~~", "g"))].map(match => match[1]);
const withoutComments = (code: string) => code.split("\n")
  .map(line => line.replace(/\s+#.*$/, "").replace(/"""[^"]*"""/, '"""doc"""').trimEnd()).join("\n");
const figures = (text: string) => [...text.matchAll(/<img src="([^"]+)"[^>]*width="(\d+)" height="(\d+)"/g)].map(match => match.slice(1));
const prose = (text: string) => body(text).replace(/~~~[\s\S]*?~~~/g, "");

describe("bilingual linear regression and least squares lesson", () => {
  it("opens the new Regression and Classification Models topic after the learning pipeline lesson", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.equal(en.title, "Linear Regression and Ordinary Least Squares");
    assert.equal(zh.title, "线性回归与最小二乘法");
    for (const title of [en.title, zh.title, en.socialTitle, zh.socialTitle]) assert.doesNotMatch(title, /^\s*\d+(\.\d+)*\s/);
    assert.equal(en.topic, "Regression and Classification Models");
    assert.equal(aiTopicName(en.topic, "zh-CN"), "回归与分类模型");
    assert.equal(aiTopicName(en.topic, "en"), "Regression and Classification Models");
    assert.equal(en.order, 26);
    assert.equal(en.lang, "en");
    assert.equal(en.draft, false);
    assert.ok(en.socialTitle.length < 65 && en.socialDescription.length < 145);
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    const entries = [slug, previous].map(id => {
      const data = metadata(readFileSync(new URL(`../src/content/ai/${id}.md`, import.meta.url), "utf8"));
      return { id, data: { ...data, date: new Date(data.date) } };
    });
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
    assert.equal(blocks(english, "math").length, 12);
    assert.deepEqual(blocks(chinese, "math"), blocks(english, "math"));
    assert.deepEqual(blocks(chinese, "text"), blocks(english, "text"));
    assert.equal(blocks(english, "python").length, 1);
    assert.equal(withoutComments(blocks(chinese, "python")[0]), withoutComments(blocks(english, "python")[0]));
    assert.match(blocks(chinese, "python")[0], /# 基于 SVD 的最小二乘/);
    const en = figures(english), zh = figures(chinese);
    assert.deepEqual(en.map(([src]) => src.split("/").at(-1)), ["projection-geometry-en.svg", "collinearity-contours-en.svg", "solver-precision-en.svg"]);
    assert.deepEqual(zh.map(([src, w, h]) => [src.replace(/-zh\.svg$/, ""), w, h]), en.map(([src, w, h]) => [src.replace(/-en\.svg$/, ""), w, h]));
    for (const [src, width, height] of [...en, ...zh]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`^<svg [^>]*width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="title"`));
      assert.match(svg, src.endsWith("-zh.svg") ? /xml:lang="zh-CN"/ : /xml:lang="en"/);
      assert.equal(/[\u3400-\u9fff]/.test(svg), src.endsWith("-zh.svg"));
      assert.doesNotMatch(svg, /\b\d+\.\d+\s+(Linear|线性)/);
    }
    // The figure that follows each paragraph refers to the same figure number in both languages.
    const figureNumbers = (text: string, word: RegExp) => body(text).split("<figure>").slice(0, -1)
      .map(chunk => [...chunk.matchAll(word)].map(match => match[1]).at(-1));
    assert.deepEqual(figureNumbers(english, /Figure (\d)/g), ["1", "2", "3"]);
    assert.deepEqual(figureNumbers(chinese, /图 (\d)/g), ["1", "2", "3"]);
    assert.equal((english.match(/<figcaption>Figure \d\./g) ?? []).length, 3);
    assert.equal((chinese.match(/<figcaption>图 \d。/g) ?? []).length, 3);
    const refs = (text: string) => [...text.matchAll(/^- [^\n]*\]\((https:[^)]+)\)/gm)].map(match => match[1]);
    assert.equal(refs(english).length, 2);
    assert.deepEqual(refs(chinese), refs(english));
  });

  it("reports numbers that agree with the verified script output and the hand calculations", () => {
    const output = blocks(english, "text")[0];
    for (const line of ["hand example: w = [1.  1.9] residuals = [ 0.1  0.2 -0.7  0.4]",
      "w (svd) = [  6.939   1.198  -0.196 -20.513]", "cond(X_train) = 164.2",
      "test  MAE = 2.576, RMSE = 3.368, R^2 = 0.964", "mean-only baseline, test: MAE = 15.452, RMSE = 17.770, R^2 = -0.004",
      "sd of w1, w2: measured [1.07 1.07] theory [1.067 1.062]", "share of fits with w2 < 0 = 0.184",
      "1e-07   1.87e+07   3.47e+14     1.9e-02   7.0e-11   6.0e-12"])
      assert.ok(output.includes(line), line);
    // Hand example: X^T X = [[4, 10], [10, 30]], X^T y = [23, 67].
    const w0 = (30 * 23 - 10 * 67) / 20, w1 = (-10 * 23 + 4 * 67) / 20;
    assert.deepEqual([w0, w1], [1, 1.9]);
    const residuals = [3, 5, 6, 9].map((y, i) => y - (w0 + w1 * (i + 1)));
    assert.equal(residuals.reduce((a, b) => a + b, 0).toFixed(12), "0.000000000000");
    assert.equal(residuals.reduce((a, r, i) => a + (i + 1) * r, 0).toFixed(12), "0.000000000000");
    assert.equal(residuals.reduce((a, r) => a + r * r, 0).toFixed(2), "0.70");
    assert.equal((1 - 0.7 / 18.75).toFixed(3), "0.963");
    // Exercise 1.
    assert.equal((1 - (1 / 6) / (42 / 9)).toFixed(3), "0.964");
    // Variance formulas against the measured spread.
    assert.equal(Math.sqrt(2 / (50 * (1 + 0.992))).toFixed(3), "0.142");
    assert.equal((1.07 / 0.135).toFixed(1), "7.9");
    assert.equal((15.452 / 2.576).toFixed(1), "6.0");
    for (const text of [english, chinese])
      for (const value of ["164.2", "8.0 × 10⁻¹⁴", "6.7 × 10⁻¹⁵", "2.922", "3.368", "0.964", "15.452", "2.576",
        "0.135", "0.151", "1.067", "1.062", "18.4%", "0.201", "0.142", "3.47 × 10¹⁴", "1.9 × 10⁻²", "7.0 × 10⁻¹¹", "6.0 × 10⁻¹²"])
        assert.ok(prose(text).includes(value), value);
  });

  it("ends with four takeaways, three exercises, answer guidance, and a transition to ridge regression and lasso", () => {
    const section = (text: string, start: string, end: string) => text.split(start)[1].split(end)[0];
    assert.equal((section(english, "## Learning checks\n", "### Exercises").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(english, "### Exercises\n", "### Answer guidance").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(english, "### Answer guidance\n", "### References").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "## 学习检查\n", "### 练习").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(chinese, "### 练习\n", "### 参考解答").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "### 参考解答\n", "### 参考文献").match(/^\d+\./gm) ?? []).length, 3);
    assert.match(english.trimEnd().split("\n").at(-1)!, /The next section, \*Ridge Regression and Lasso\*/);
    assert.match(chinese.trimEnd().split("\n").at(-1)!, /下一节《岭回归与 Lasso》/);
  });

  it("keeps the main English prose near the requested length", () => {
    const main = prose(english).split("## Learning checks")[0]
      .replace(/<figure>[\s\S]*?<\/figure>/g, "").replace(/<div class="table-scroll"[\s\S]*?<\/div>/g, "").replace(/`[^`]*`/g, " ");
    const words = main.match(/[A-Za-z][\w'’-]*/g) ?? [];
    assert.ok(words.length >= 1200 && words.length <= 2100, `${words.length} words`);
  });

  it("avoids prohibited wording and contrast patterns in both languages", () => {
    assert.doesNotMatch(prose(english), /[\u3400-\u9fff]/);
    const svgText = ["projection-geometry", "collinearity-contours", "solver-precision"].flatMap(name => ["en", "zh"]
      .map(lang => readFileSync(new URL(`../public/images/ai/linear-regression-ols/${name}-${lang}.svg`, import.meta.url), "utf8")));
    for (const text of [prose(english), prose(chinese), ...svgText]) assert.doesNotMatch(text, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game-changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|In short|The simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|, not |—not /i);
    for (const text of [prose(chinese), ...svgText]) assert.doesNotMatch(text, /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/);
    assert.doesNotMatch(prose(english), /\?/);
  });
});
