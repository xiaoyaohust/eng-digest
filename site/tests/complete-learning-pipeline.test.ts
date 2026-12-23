import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";
import { newestFirst } from "../src/lib/contentOrdering.ts";

const slug = "complete-learning-pipeline-from-scratch";
const previous = "cross-validation-and-hyperparameter-search";
const english = readFileSync(new URL(`../src/content/ai/${slug}.md`, import.meta.url), "utf8");
const chinese = readFileSync(new URL(`../src/content/translations/ai/${slug}.md`, import.meta.url), "utf8");
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const blocks = (text: string, lang: string) => [...text.matchAll(new RegExp("~~~" + lang + "\\n([\\s\\S]*?)\\n~~~", "g"))].map(match => match[1]);
const withoutComments = (code: string) => code.split("\n")
  .map(line => line.replace(/\s+#.*$/, "").replace(/"""[^"]*"""/, '"""doc"""').trimEnd()).join("\n");
const figures = (text: string) => [...text.matchAll(/<img src="([^"]+)"[^>]*width="(\d+)" height="(\d+)"/g)].map(match => match.slice(1));

describe("bilingual complete learning pipeline lesson", () => {
  it("joins its AI Foundations topic and follows the previous lesson in reading order", () => {
    const en = metadata(english), zh = metadata(chinese);
    assert.equal(en.title, "Implementing a Complete Learning Pipeline from Scratch");
    assert.doesNotMatch(en.title, /^\d+\.\d+\s/);
    assert.doesNotMatch(zh.title, /^\d+\.\d+\s/);
    assert.equal(en.topic, "A Unified Framework for Machine Learning");
    assert.equal(aiTopicName(en.topic, "zh-CN"), "机器学习的统一框架");
    assert.equal(en.order, 25);
    assert.equal(en.lang, "en");
    assert.equal(en.draft, false);
    assert.ok(en.socialTitle.length < 65 && en.socialDescription.length < 145);
    assert.equal(zh.title, "从头实现一个完整学习流程");
    assert.equal(zh.lang, "zh-CN");
    assert.equal(zh.draft, false);
    const entries = [slug, previous].map(id => {
      const data = metadata(readFileSync(new URL(`../src/content/ai/${id}.md`, import.meta.url), "utf8"));
      return { id, data: { ...data, date: new Date(data.date) } };
    });
    assert.equal(entries[1].data.topic, en.topic);
    assert.equal(entries[1].data.order, 24);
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
      return [];
    });
    assert.deepEqual(outline(chinese), outline(english));
    assert.equal(blocks(english, "math").length, 8);
    assert.deepEqual(blocks(chinese, "math"), blocks(english, "math"));
    assert.deepEqual(blocks(chinese, "text"), blocks(english, "text"));
    assert.equal(blocks(english, "python").length, 1);
    assert.equal(withoutComments(blocks(chinese, "python")[0]), withoutComments(blocks(english, "python")[0]));
    assert.match(blocks(chinese, "python")[0], /# 闭式解/);
    const en = figures(english), zh = figures(chinese);
    assert.equal(en.length, 3);
    assert.deepEqual(zh.map(([src, w, h]) => [src.replace(/-zh\.svg$/, ""), w, h]), en.map(([src, w, h]) => [src.replace(/-en\.svg$/, ""), w, h]));
    for (const [src] of [...en, ...zh]) {
      const svg = readFileSync(new URL(`../public${src}`, import.meta.url), "utf8");
      assert.match(svg, /^<svg [^>]*viewBox="0 0 480 \d+" role="img" aria-labelledby="title"/);
      assert.match(svg, src.endsWith("-zh.svg") ? /xml:lang="zh-CN"/ : /xml:lang="en"/);
      assert.equal(/[\u3400-\u9fff]/.test(svg), src.endsWith("-zh.svg"));
    }
    assert.equal((english.match(/<figcaption>Figure \d\./g) ?? []).length, 3);
    assert.equal((chinese.match(/<figcaption>图 \d。/g) ?? []).length, 3);
    const refs = (text: string) => [...text.matchAll(/^- [^\n]*\]\((https:[^)]+)\)/gm)].map(match => match[1]);
    assert.equal(refs(english).length, 3);
    assert.deepEqual(refs(chinese), refs(english));
  });

  it("reports numbers that agree with the verified script output", () => {
    const output = blocks(english, "text")[0];
    for (const line of ["gradient check relative error: 2.0e-09", "selected lambda: leaky=0.1, fold-local=0.001",
      'cv_mse: {"leaky": 4.605, "fold-local": 5.408}', "test_mse: 6.619", "test_se: 1.563",
      "baseline_test_mse: 10.254", "fresh_mse: 5.666", "kept_columns: [0, 1, 2, 17, 27, 28, 29, 44]"])
      assert.ok(output.includes(line), line);
    const round3 = (value: number) => Math.round(value * 1000) / 1000;
    assert.equal(round3(5.666 - 4.605), 1.061);
    assert.equal(round3(5.666 - 5.408), 0.258);
    assert.equal(round3(10.254 - 6.619), 3.635);
    assert.equal((6.619 - 2 * 1.563).toFixed(1), "3.5");
    assert.equal((6.619 + 2 * 1.563).toFixed(1), "9.7");
    assert.equal((400 / 0.5) ** 2, 640000);
    assert.equal(((9 - 5) / Math.sqrt(5)).toFixed(3), "1.789");
    assert.equal(((9 - 5.8) / Math.sqrt(32.8 / 5)).toFixed(3), "1.249");
    for (const text of [english, chinese])
      for (const value of ["4.605", "5.408", "5.666", "1.061", "0.258", "6.619", "1.563", "3.635", "10.254", "3.976"])
        assert.ok(body(text).replace(/~~~[\s\S]*?~~~/g, "").includes(value), value);
  });

  it("ends with four takeaways, three exercises, answer guidance, and a transition to 12.1", () => {
    const section = (text: string, start: string, end: string) => text.split(start)[1].split(end)[0];
    assert.equal((section(english, "## Learning checks\n", "### Exercises").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(english, "### Exercises\n", "### Answer guidance").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(english, "### Answer guidance\n", "### References").match(/^\d+\./gm) ?? []).length, 3);
    assert.equal((section(chinese, "## 学习检查\n", "### 练习").match(/^- /gm) ?? []).length, 4);
    assert.equal((section(chinese, "### 练习\n", "### 参考解答").match(/^\d+\./gm) ?? []).length, 3);
    assert.match(english.trimEnd().split("\n").at(-1)!, /^Section 12\.1, \*Linear Regression and Ordinary Least Squares\*/);
    assert.match(chinese.trimEnd().split("\n").at(-1)!, /^12\.1 节《线性回归与最小二乘法》/);
  });

  it("avoids prohibited wording and contrast patterns in both languages", () => {
    const prose = (text: string) => body(text).replace(/~~~[\s\S]*?~~~/g, "");
    assert.doesNotMatch(prose(english), /[\u3400-\u9fff]/);
    for (const text of [english, chinese]) assert.doesNotMatch(prose(text), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game-changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?)\b|in this digital age|at the end of the day|think outside the box|Conclusion:|In short|The simplest mental model is|it['’]s worth noting|what['’]s important is|isn['’]t about|, not |—not /i);
    assert.doesNotMatch(prose(chinese), /深入探讨|赋能|真正|解锁|拥抱|颠覆|革命性|鲁棒|健壮|稳健|格局|全景|范式|生态|旅程|路线图|归根结底|跳出框框|结论：|简而言之|总之|值得注意|值得一提|重要的是|关键在于|不是[^。]*而是|而非|利用|提升|？/);
  });
});
