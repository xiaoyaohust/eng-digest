import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";
import { newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "logistic-regression-and-probability-prediction";
const previous = "ridge-regression-and-lasso";
const english = readFileSync(new URL(`../src/content/ai/${slug}.md`, import.meta.url), "utf8");
const chinese = readFileSync(new URL(`../src/content/translations/ai/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const blocks = (text: string, lang: string) => [...text.matchAll(new RegExp("~~~" + lang + "\\n([\\s\\S]*?)\\n~~~", "g"))].map(match => match[1]);
const withoutComments = (code: string) => code.split("\n")
  .map(line => line.replace(/\s+#.*$/, "").replace(/"""[^"]*"""/, '"""doc"""').trimEnd()).join("\n");
const figures = (text: string) => [...text.matchAll(/<img src="([^"]+)"[^>]*width="(\d+)" height="(\d+)"/g)].map(match => match.slice(1));
const prose = (text: string) => body(text).replace(/~~~[\s\S]*?~~~/g, "");

describe("bilingual logistic regression lesson", () => {
  it("joins the existing Regression and Classification Models topic after the ridge and lasso lesson", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.equal(en.title, "Logistic Regression and Probability Prediction");
    assert.equal(zh.title, "逻辑回归与概率预测");
    for (const title of [en.title, zh.title, en.socialTitle, zh.socialTitle]) assert.doesNotMatch(title, /^\s*\d+(\.\d+)*\s/);
    assert.equal(en.topic, "Regression and Classification Models");
    assert.equal(aiTopicName(en.topic, "zh-CN"), "回归与分类模型");
    assert.equal(aiTopicName(en.topic, "en"), "Regression and Classification Models");
    assert.equal(en.order, 28);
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
    assert.equal(blocks(english, "math").length, 10);
    assert.deepEqual(blocks(chinese, "math"), blocks(english, "math"));
    assert.deepEqual(blocks(chinese, "text"), blocks(english, "text"));
    assert.equal(blocks(english, "python").length, 1);
    assert.equal(withoutComments(blocks(chinese, "python")[0]), withoutComments(blocks(english, "python")[0]));
    assert.match(blocks(chinese, "python")[0], /# 只由 40 个训练行计算/);
    const en = figures(english), zh = figures(chinese);
    assert.deepEqual(en.map(([src]) => src.split("/").at(-1)), ["line-and-sigmoid-en.svg", "cross-entropy-loss-en.svg", "separable-training-en.svg"]);
    assert.deepEqual(zh.map(([src, w, h]) => [src.replace(/-zh\.svg$/, ""), w, h]), en.map(([src, w, h]) => [src.replace(/-en\.svg$/, ""), w, h]));
    for (const [src, width, height] of [...en, ...zh]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`^<svg [^>]*width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="title"`));
      assert.match(svg, src.endsWith("-zh.svg") ? /xml:lang="zh-CN"/ : /xml:lang="en"/);
      assert.equal(/[\u3400-\u9fff]/.test(svg), src.endsWith("-zh.svg"));
      assert.doesNotMatch(svg, /\b\d+\.\d+\s+(Logistic|逻辑)/);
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
    for (const line of ["line 0.1667 x -0.2500, at 1, 6, 30 days: -0.083 0.750 4.750, crosses 0.5 at 4.50",
      "0.387 0.506 1.078, crosses 0.5 at 5.73", "loss 0.6212 grad [ 0.1458 -0.0625] 0.0625",
      "updated w [0.5473 1.1611] b -0.7556 loss 0.5977 odds ratios [1.729 3.193]", "naive inf stable 40.0", "| chosen 0.1",
      "lam=0        10     2.52      0.2325      0.526       0.171", "lam=0     10000    34.70      0.0037      5.299       0.266",
      "lam=0.1   10000     1.36      0.3376      0.490       0.162", "training rate 0.660 0.234 | of the true probabilities 0.387 0.125",
      "smallest training margin: lam=0 3.74", "3565 rows, mean p 0.997, canceled 0.636", "248 rows, mean p 0.934, canceled 0.964",
      "offer to everyone costs 6281", "22 separated, median test loss 2.958 vs 0.516, penalty better in 40"])
      assert.ok(output.includes(line), line);
    const sigmoid = (z: number) => 1 / (1 + Math.exp(-z));
    const close = (actual: number, expected: number, digits = 4) => assert.equal(actual.toFixed(digits), expected.toFixed(digits));
    // Hand example: rows A to D, one gradient step with learning rate 1.
    const rows = [[0, 0], [1, 0], [2, 0], [1, 1]], labels = [0, 1, 0, 1];
    const step = ([w1, w2, b]: number[]) => {
      const p = rows.map(([x1, x2]) => sigmoid(w1 * x1 + w2 * x2 + b));
      const mean = (weight: (row: number) => number) => p.reduce((sum, value, row) => sum + (value - labels[row]) * weight(row), 0) / 4;
      return { p, loss: -p.reduce((sum, value, row) => sum + Math.log(labels[row] ? value : 1 - value), 0) / 4,
        gradient: [mean(row => rows[row][0]), mean(row => rows[row][1]), mean(() => 1)] };
    };
    const start = [Math.log(2), Math.log(3), -Math.log(2)], first = step(start);
    [1 / 3, 1 / 2, 2 / 3, 3 / 4].forEach((value, row) => close(first.p[row], value, 10));
    close(first.loss, Math.log(12) / 4, 10);
    [7 / 48, -1 / 16, 1 / 16].forEach((value, index) => close(first.gradient[index], value, 10));
    const updated = start.map((value, index) => value - first.gradient[index]);
    [0.5473, 1.1611, -0.7556].forEach((value, index) => close(updated[index], value));
    close(step(updated).loss, 0.5977);
    close(Math.exp(updated[0]), 1.729, 3);
    close(Math.exp(updated[1]), 3.193, 3);
    // Introductory line, figure 2, decision threshold, and exercises.
    close((1 - 4.75) ** 2, 14.06, 2);
    [[0.9, 0.11], [0.5, 0.69], [0.01, 4.61]].forEach(([p, loss]) => close(-Math.log(p), loss, 2));
    assert.equal(10 / (10 + 40), 0.2);
    assert.equal(45 / (45 + 5), 0.9);
    close(12 / 13, 0.923, 3);
    close(Math.log(13), 2.565, 3);
    close(Math.log1p(Math.exp(3)), 3.049, 3);
    close(Math.exp(0.6), 1.82, 2);
    for (const text of [english, chinese])
      for (const value of ["−0.083", "4.750", "0.506", "5.73", "14.06", "0.5977", "1.729", "3.193", "3.74", "0.2325", "0.0037", "0.526", "5.299", "0.660",
        "34.70", "1.36", "0.490", "0.387", "275", "245", "3,565", "0.997", "63.6%", "248", "0.934", "96.4%", "6,760", "6,565", "6,281", "6,695", "4,462",
        "3,338", "2.958", "0.516", "2.565", "3.049", "1.82"])
        assert.ok(prose(text).includes(value), value);
  });

  it("uses one penalty convention and leaves the bias unpenalized in the equations and the code", () => {
    assert.ok(blocks(english, "math").join("\n").includes("\\mathcal L(w,b)+\\frac{\\lambda}{2}\\lVert w\\rVert_2^2"));
    assert.ok(blocks(english, "python")[0].includes("/ len(y) + lam * w, residual.mean()"));
    for (const text of [english, chinese]) assert.ok(prose(text).includes("`λ = 1/(ns²)`"));
  });

  it("ends with four takeaways, three exercises, answer guidance, and a transition to multiclass classification", () => {
    const section = (text: string, start: string, end: string) => text.split(start)[1].split(end)[0];
    assert.equal((section(english, "## Learning checks\n", "### Exercises").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(english, "### Exercises\n", "### Answer guidance").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(english, "### Answer guidance\n", "### References").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "## 学习检查\n", "### 练习").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(chinese, "### 练习\n", "### 参考解答").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "### 参考解答\n", "### 参考文献").match(/^\d+\./gm) ?? []).length, 3);
    assert.match(english.trimEnd().split("\n").at(-1)!, /The next section, \*Multiclass Classification and Class Imbalance\*/);
    assert.match(chinese.trimEnd().split("\n").at(-1)!, /下一节《多分类与类别不平衡》/);
  });

  it("keeps the main English prose near the requested length", () => {
    const main = prose(english).split("## Learning checks")[0]
      .replace(/<figure>[\s\S]*?<\/figure>/g, "").replace(/<div class="table-scroll"[\s\S]*?<\/div>/g, "").replace(/`[^`]*`/g, " ");
    const words = main.match(/[A-Za-z][\w'’-]*/g) ?? [];
    assert.ok(words.length >= 1200 && words.length <= 2100, `${words.length} words`);
  });

  it("avoids prohibited wording and contrast patterns in both languages", () => {
    assert.doesNotMatch(prose(english), /[\u3400-\u9fff]/);
    const svgText = ["line-and-sigmoid", "cross-entropy-loss", "separable-training"].flatMap(name => ["en", "zh"]
      .map(lang => readFileSync(new URL(`../public/images/ai/logistic-regression/${name}-${lang}.svg`, import.meta.url), "utf8")));
    for (const text of [prose(english), prose(chinese), ...svgText]) assert.doesNotMatch(text, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game-changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|In short|The simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|, not |—not /i);
    for (const text of [prose(chinese), ...svgText]) assert.doesNotMatch(text, /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/);
    assert.doesNotMatch(prose(english), /\?/);
  });
});
