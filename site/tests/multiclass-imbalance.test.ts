import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";
import { newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "multiclass-classification-and-class-imbalance";
const previous = "logistic-regression-and-probability-prediction";
const english = readFileSync(new URL(`../src/content/ai/${slug}.md`, import.meta.url), "utf8");
const chinese = readFileSync(new URL(`../src/content/translations/ai/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const blocks = (text: string, lang: string) => [...text.matchAll(new RegExp("~~~" + lang + "\\n([\\s\\S]*?)\\n~~~", "g"))].map(match => match[1]);
const withoutComments = (code: string) => code.split("\n")
  .map(line => line.replace(/\s+#.*$/, "").replace(/"""[^"]*"""/, '"""doc"""').trimEnd()).join("\n");
const figures = (text: string) => [...text.matchAll(/<img src="([^"]+)"[^>]*width="(\d+)" height="(\d+)"/g)].map(match => match.slice(1));
const prose = (text: string) => body(text).replace(/~~~[\s\S]*?~~~/g, "");

describe("bilingual multiclass classification lesson", () => {
  it("joins the existing Regression and Classification Models topic after the logistic regression lesson", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.equal(en.title, "Multiclass Classification and Class Imbalance");
    assert.equal(zh.title, "多分类与类别不平衡");
    for (const title of [en.title, zh.title, en.socialTitle, zh.socialTitle]) assert.doesNotMatch(title, /^\s*\d+(\.\d+)*\s/);
    assert.equal(en.topic, "Regression and Classification Models");
    assert.equal(aiTopicName(en.topic, "zh-CN"), "回归与分类模型");
    assert.equal(aiTopicName(en.topic, "en"), "Regression and Classification Models");
    assert.equal(en.order, 29);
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
    assert.match(blocks(chinese, "python")[0], /# 只重复训练行/);
    const en = figures(english), zh = figures(chinese);
    assert.deepEqual(en.map(([src]) => src.split("/").at(-1)), ["three-strategies-en.svg", "weights-and-boundaries-en.svg", "measured-comparison-en.svg"]);
    assert.deepEqual(zh.map(([src, w, h]) => [src.replace(/-zh\.svg$/, ""), w, h]), en.map(([src, w, h]) => [src.replace(/-en\.svg$/, ""), w, h]));
    for (const [src, width, height] of [...en, ...zh]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, new RegExp(`^<svg [^>]*width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="title"`));
      assert.match(svg, src.endsWith("-zh.svg") ? /xml:lang="zh-CN"/ : /xml:lang="en"/);
      assert.equal(/[\u3400-\u9fff]/.test(svg), src.endsWith("-zh.svg"));
      assert.doesNotMatch(svg, /\b\d+\.\d+\s+(Multiclass|多分类)/);
    }
    // The figure that follows each paragraph refers to the same figure number in both languages.
    const figureNumbers = (text: string, word: RegExp) => body(text).split("<figure>").slice(0, -1)
      .map(chunk => [...chunk.matchAll(word)].map(match => match[1]).at(-1));
    assert.deepEqual(figureNumbers(english, /Figure (\d)/g), ["1", "2", "3"]);
    assert.deepEqual(figureNumbers(chinese, /图 (\d)/g), ["1", "2", "3"]);
    assert.equal((english.match(/<figcaption>Figure \d\./g) ?? []).length, 3);
    assert.equal((chinese.match(/<figcaption>图 \d。/g) ?? []).length, 3);
    const refs = (text: string) => [...text.matchAll(/^- [^\n]*\]\((https:[^)]+)\)/gm)].map(match => match[1]);
    assert.equal(refs(english).length, 7);
    assert.deepEqual(refs(chinese), refs(english));
  });

  it("reports numbers that agree with the verified script output and the hand calculations", () => {
    const output = blocks(english, "text")[0];
    for (const line of ["sum 1.2729 p [0.7856 0.1753 0.0391]", "loss 3.2413 grad [ 0.7856  0.1753 -0.9609] | weight 5: loss 16.2066 grad [ 3.928   0.8765 -4.8044]",
      "naive [nan nan nan] stable [0.7856 0.1753 0.0391]", "train [5100  720  180] test [3400  480  120] alpha [ 0.392  2.778 11.111]",
      "[[3332, 66, 2], [224, 234, 22], [11, 56, 53]]", "[[2877, 495, 28], [68, 306, 106], [2, 24, 94]]"])
      assert.ok(output.includes(line), line);
    // accuracy, three recalls, emergency precision, macro-F1, mean emergency probability, cost per 1,000
    const row = (name: string) => output.split("\n").find(line => line.startsWith(name))!.slice(name.length).trim().split(/\s+/).map(Number);
    const results: Record<string, number[]> = {
      "A standard, argmax": [0.905, 0.980, 0.487, 0.442, 0.688, 0.685, 0.030, 553], "A standard, cost": [0.822, 0.865, 0.498, 0.908, 0.356, 0.614, 0.030, 307],
      "B weighted, argmax": [0.819, 0.846, 0.637, 0.783, 0.412, 0.639, 0.077, 329], "B weighted, cost": [0.549, 0.565, 0.333, 0.967, 0.168, 0.393, 0.077, 536],
      "C oversampled, argmax": [0.819, 0.846, 0.635, 0.783, 0.410, 0.638, 0.078, 330], "B corrected, cost": [0.826, 0.869, 0.502, 0.892, 0.360, 0.618, 0.030, 310] };
    for (const [name, values] of Object.entries(results)) assert.deepEqual(row(name), values, name);
    const near = (actual: number[], expected: number[], digits = 4) => assert.deepEqual(actual.map(v => +v.toFixed(digits)), expected);
    // The printed confusion matrices reproduce the printed metrics.
    const cost = [[0, 5, 40], [1, 0, 10], [2, 1, 0]];
    for (const [name, m] of [["A standard, argmax", [[3332, 66, 2], [224, 234, 22], [11, 56, 53]]], ["B weighted, argmax", [[2877, 495, 28], [68, 306, 106], [2, 24, 94]]]] as [string, number[][]][]) {
      const actual = m.map(r => r.reduce((s, v) => s + v)), chosen = [0, 1, 2].map(k => m[0][k] + m[1][k] + m[2][k]);
      const total = m.flatMap((r, k) => r.map((count, a) => count * cost[a][k])).reduce((s, v) => s + v);
      near([(m[0][0] + m[1][1] + m[2][2]) / 4000, ...m.map((r, k) => r[k] / actual[k]), m[2][2] / chosen[2],
        m.reduce((s, r, k) => s + 2 * r[k] / (actual[k] + chosen[k]), 0) / 3], results[name].slice(0, 6), 3);
      assert.ok(Math.abs(total / 4 - results[name][7]) <= 0.5);
    }
    // Hand example, exercises, and the figure's bars.
    const softmax = (z: number[]) => { const m = Math.max(...z), e = z.map(v => Math.exp(v - m)), s = e.reduce((a, v) => a + v); return e.map(v => v / s); };
    const p = softmax([2, 0.5, -1]), q = softmax([1, 2, 0]);
    near([...p, -Math.log(p[2]), -5 * Math.log(p[2]), 5 * p[0], 5 * p[1], 5 * (p[2] - 1)], [0.7856, 0.1753, 0.0391, 3.2413, 16.2066, 3.928, 0.8765, -4.8044]);
    near([...q, -Math.log(q[2]), -8 * Math.log(q[2]), 8 * q[0], 8 * q[1], 8 * (q[2] - 1)], [0.2447, 0.6652, 0.09, 2.4076, 19.2608, 1.9578, 5.3219, -7.2798]);
    const odds = 9 * 0.01 / 0.99;
    near([odds, odds / (1 + odds)], [0.0909, 0.0833]);
    const risk = (v: number[]) => cost.map(r => r.reduce((s, c, k) => s + c * v[k], 0));
    const weighted = [0.9, 0.07, 0.03].map((v, k) => v * [0.392, 2.778, 11.111][k]), sum = weighted.reduce((s, v) => s + v);
    near(risk([0.9, 0.07, 0.03]), [1.55, 1.2, 1.87], 2);
    near(weighted.map(v => v / sum), [0.401, 0.221, 0.379], 3);
    near(risk(weighted.map(v => v / sum)), [16.25, 4.19, 1.02], 2);
    for (const lang of ["en", "zh"]) {
      const svg = readFileSync(new URL(`../public/images/ai/multiclass-imbalance/measured-comparison-${lang}.svg`, import.meta.url), "utf8");
      for (const value of ["0.905", "0.819", "0.442", "0.783", "0.688", "0.412", "0.410", "0.685", "0.639", "0.638", "0.030", "0.077", "0.078"]) assert.ok(svg.includes(`>${value}<`), value);
    }
    for (const text of [english, chinese])
      for (const value of ["1.45", "4,950", "16.2066", "−4.8044", "0.850", "0.905", "0.783", "0.688", "0.412", "0.685", "0.639", "553", "329", "0.077", "0.078", "307", "536", "310", "305", "546",
        "2.4076", "19.2608", "−7.2798", "0.0909", "0.083", "1.55", "16.25"])
        assert.ok(prose(text).includes(value), value);
  });

  it("defines the prior correction and splits before resampling in both the text and the code", () => {
    const code = blocks(english, "python")[0];
    assert.ok(blocks(english, "math").join("\n").includes("\\log\\frac{\\pi_k}{\\tilde\\pi_k}"));
    assert.ok(code.includes('log_softmax(log_p["B weighted"] - np.log(alpha))'));
    assert.ok(code.indexOf("make_split(rng)\n    alpha, models = train_models(X, y, rng)") > 0);
    assert.ok(code.includes("X[train].mean(axis=0), X[train].std(axis=0)"));
  });

  it("ends with four takeaways, three exercises, answer guidance, and a transition to support vector machines", () => {
    const section = (text: string, start: string, end: string) => text.split(start)[1].split(end)[0];
    assert.equal((section(english, "## Learning checks\n", "### Exercises").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(english, "### Exercises\n", "### Answer guidance").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(english, "### Answer guidance\n", "### References").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "## 学习检查\n", "### 练习").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(chinese, "### 练习\n", "### 参考解答").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "### 参考解答\n", "### 参考文献").match(/^\d+\./gm) ?? []).length, 3);
    assert.match(english.trimEnd().split("\n").at(-1)!, /The next section, \*Support Vector Machines and Kernel Methods\*/);
    assert.match(chinese.trimEnd().split("\n").at(-1)!, /下一节《支持向量机与核方法》/);
  });

  it("keeps the main English prose near the requested length", () => {
    const main = prose(english).split("## Learning checks")[0]
      .replace(/<figure>[\s\S]*?<\/figure>/g, "").replace(/<div class="table-scroll"[\s\S]*?<\/div>/g, "").replace(/`[^`]*`/g, " ");
    const words = main.match(/[A-Za-z][\w'’-]*/g) ?? [];
    assert.ok(words.length >= 1200 && words.length <= 2100, `${words.length} words`);
  });

  it("avoids prohibited wording and contrast patterns in both languages", () => {
    assert.doesNotMatch(prose(english), /[\u3400-\u9fff]/);
    const svgText = ["three-strategies", "weights-and-boundaries", "measured-comparison"].flatMap(name => ["en", "zh"]
      .map(lang => readFileSync(new URL(`../public/images/ai/multiclass-imbalance/${name}-${lang}.svg`, import.meta.url), "utf8")));
    for (const text of [prose(english), prose(chinese), ...svgText]) assert.doesNotMatch(text, /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game-changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|In short|The simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|, not |—not /i);
    for (const text of [prose(chinese), ...svgText]) assert.doesNotMatch(text, /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|数字时代|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|促进|推广|驾驭|杠杆|？/);
    assert.doesNotMatch(prose(english), /\?/);
  });
});
