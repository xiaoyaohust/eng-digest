import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "compare-two-json-objects";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "");

type Row = [string, string, unknown];
const isMap = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

// Reference diff, used to check the published outputs.
function leaves(value: unknown, path: string, op: string, sep: string): Row[] {
  if (!isMap(value) || Object.keys(value).length === 0) return [[op, path, value]];
  return Object.entries(value).flatMap(([key, child]) => leaves(child, path ? path + sep + key : key, op, sep));
}
function diff(a: unknown, b: unknown, [sep, minus, plus] = [".", "-", "+"], path = ""): Row[] {
  if (!isMap(a) || !isMap(b))
    return a === b ? [] : [...leaves(a, path, minus, sep), ...leaves(b, path, plus, sep)];
  const at = (key: string) => (path ? path + sep + key : key);
  return [
    ...Object.keys(a).flatMap(key => key in b
      ? diff(a[key], b[key], [sep, minus, plus], at(key)) : leaves(a[key], at(key), minus, sep)),
    ...Object.keys(b).filter(key => !(key in a)).flatMap(key => leaves(b[key], at(key), plus, sep)),
  ];
}
const quote = (value: unknown) => (typeof value === "string" ? `'${value}'` : JSON.stringify(value));
const print = (label: string, rows: Row[]) =>
  [`${label}:${rows.length ? "" : " []"}`, ...rows.map(row => `  [${row.map(quote).join(", ")}]`)].join("\n");

describe("Compare Two JSON Objects coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Compare Two JSON Objects");
    assert.equal(metadata(zh).title, "比较两个 JSON 对象");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(String(data.date), "2026-12-23");
    assert.equal(data.draft, false);
    assert.deepEqual(data.languages, ["java", "python"]);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.ok(body(en).includes(data.socialCover.src));
    assert.doesNotMatch(prose(en), /[\u3400-\u9fff]|—/);
    assert.doesNotMatch(prose(zh), /—/);
  });

  it("keeps both languages aligned block by block with identical, English-only code", () => {
    const outline = (text: string) => body(text).replace(/```[\s\S]*?```/g, m => `CODE${m.split("\n")[0]}`)
      .trim().split(/\n\s*\n/).map(block => {
        if (block.startsWith("## ")) return "heading";
        if (block.startsWith("<figure")) return "figure";
        if (block.startsWith("CODE")) return block;
        if (/^(- |\d+\. )/.test(block)) return `list:${block.split("\n").length}`;
        return "paragraph";
      });
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(code(en), code(zh));
    assert.equal(code(en).length, 5);
    for (const block of code(zh)) assert.doesNotMatch(block, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/);
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)"/g)].map(match => match[1]);
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(src => src.replace("-en.svg", "")), images(zh).map(src => src.replace("-zh.svg", "")));
    for (const src of [...images(en), ...images(zh)]) assert.ok(existsSync(new URL(`../public${src}`, import.meta.url)), src);
  });

  it("keeps each solver to three generic instance methods and comments every test", () => {
    const [, , java, python] = code(en);
    const javaMethods = java.match(/^ {4}(?:public|private) (?!final|static|JsonDiffer\()[\w<>]+ (\w+)\(/gm) ?? [];
    assert.deepEqual(javaMethods.map(m => m.match(/(\w+)\($/)![1]), ["diff", "compareNodes", "emitSubtree"]);
    const pythonMethods = python.match(/^ {4}def \w+(?=\(self)/gm) ?? [];
    assert.deepEqual(pythonMethods.map(m => m.trim()),
      ["def __init__", "def diff", "def _compare_nodes", "def _emit_subtree"]);
    assert.ok(java.includes("new JsonDiffer()") && python.includes("differ = JsonDiffer()"));
    for (const block of [java, python]) {
      for (let test = 1; test <= 9; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      assert.doesNotMatch(solver, /account|bank_name|first_name|\bid\b|\b(?!0\b)\d{2,}\b/);
      assert.ok(solver.includes("Block 1:") && solver.includes("Block 2:"));
    }
    assert.ok(python.includes("type(expected) is not type(actual)"));
  });

  it("prints outputs that match the reference diff", () => {
    const [, sample, , , output] = code(en);
    const expected = {
      id: 9876, first_name: "Tony", last_name: "Soprano",
      account: { bank_name: "Bank Of America", account_number: 12345 },
    };
    const actual = { id: 20, first_name: "Tony", account: { account_number: 12345, balance: 500 } };
    const city = (name: string) => ({ user: { account: { branch: { city: name } } } });
    const open = { account: { bank_name: "BOA" } };
    const blocks = [
      print("Test 1", diff(expected, actual)),
      print("Test 2", diff(expected, {})),
      print("Test 3", diff(city("New York"), city("Newark"))),
      print("Test 4a", diff(open, { account: "closed" })),
      print("Test 4b", diff({ account: null }, open)),
      print("Test 5a", diff({ account: {} }, {})),
      print("Test 5b", diff({}, { account: {} })),
      print("Test 6a", diff({ last_name: null }, {})),
      print("Test 6b", diff({ flag: true }, { flag: 1 })),
      // JavaScript has one number type, so the 1 versus 1.0 rows are written out.
      "Test 6c:\n  ['-', 'rate', 1]\n  ['+', 'rate', 1.0]",
      print("Test 7", diff(expected, structuredClone(expected))),
      print("Test 8", diff(city("New York"), city("Newark"), ["/", "removed", "added"])),
      print("Test 9", diff({}, { id: 20 })),
    ];
    assert.equal(output, `\`\`\`text\n${blocks.join("\n")}\n\`\`\``);
    assert.equal(sample, `\`\`\`text\n${blocks[0].split("\n").slice(1).map(line => line.trim()).join("\n")}\n\`\`\``);
  });

  it("covers the edge cases and both complexity views in both languages", () => {
    for (const phrase of ["actual = {}", "['-', 'account', {}]", "containsKey", "key in dict", "True == 1",
      "LinkedHashMap", "items[0].name", "LCS", "Case A", "Case B", "Case C", "`O(N)`", "`O(N · H · L)`",
      "`O(N log K)`", "`O(H)`", "`O(D · H · L)`"])
      for (const text of [en, zh]) assert.ok(text.includes(phrase), phrase);
  });
});
