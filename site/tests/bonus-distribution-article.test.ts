import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "bonus-distribution-with-caps";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "");

// Reference water-filling allocation, used to check the published outputs.
function allocate(total: number, caps: number[], names: string[]) {
  const n = caps.length;
  const byCap = [...caps.keys()].sort((a, b) => caps[a] - caps[b]);
  const amounts = new Array(n).fill(0);
  let remaining = total;
  let next = 0;
  while (next < n && caps[byCap[next]] <= Math.floor(remaining / (n - next))) {
    amounts[byCap[next]] = caps[byCap[next]];
    remaining -= caps[byCap[next++]];
  }
  if (next === n) return amounts;
  const active = n - next;
  const base = Math.floor(remaining / active);
  const extra = remaining % active;
  byCap.slice(next).sort((a, b) => (names[a] < names[b] ? -1 : names[a] > names[b] ? 1 : a - b))
    .forEach((index, rank) => { amounts[index] = base + (rank < extra ? 1 : 0); });
  return amounts;
}

describe("Bonus Distribution with Caps coding guide", () => {
  it("publishes an English Coding article with an aligned Chinese translation and untitled numbering", () => {
    const data = metadata(en);
    assert.equal(data.title, "Bonus Distribution with Caps");
    assert.equal(metadata(zh).title, "带上限的奖金分配");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(String(data.date), "2026-12-21");
    assert.equal(data.draft, false);
    assert.deepEqual(data.languages, ["java", "python"]);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    assert.ok(body(en).includes(data.socialCover.src));
    assert.doesNotMatch(prose(en), /[\u3400-\u9fff]|—/);
  });

  it("keeps both languages aligned block by block with identical, English-only code", () => {
    const outline = (text: string) => body(text).replace(/```[\s\S]*?```/g, m => `CODE${m.split("\n")[0]}`)
      .trim().split(/\n\s*\n/).map(block => {
        if (block.startsWith("## ")) return "heading";
        if (block.startsWith("<figure")) return "figure";
        if (block.startsWith("<div") || block.startsWith("</div")) return "region";
        if (block.startsWith("|")) return `table:${block.split("\n").length}`;
        if (block.startsWith("CODE")) return block;
        if (/^(- |\d+\. )/.test(block)) return `list:${block.split("\n").length}`;
        return "paragraph";
      });
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(code(en), code(zh));
    assert.equal(code(en).length, 3);
    for (const block of code(zh)) assert.doesNotMatch(block, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/);
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)"/g)].map(match => match[1]);
    assert.deepEqual(images(en).map(src => src.replace("-en.svg", "")), images(zh).map(src => src.replace("-zh.svg", "")));
    for (const src of [...images(en), ...images(zh)]) assert.ok(existsSync(new URL(`../public${src}`, import.meta.url)), src);
  });

  it("keeps the main solvers small, generic, and commented test by test", () => {
    const [java, python] = code(en);
    const javaMethods = java.match(/^ {4}public (?!record|static void main|BonusDistributor\()[\w<>\[\]]+ \w+\(/gm) ?? [];
    assert.deepEqual(javaMethods.map(m => m.trim()), ["public long[] distribute(", "public String describe("]);
    const pythonMethods = python.match(/^ {4}def \w+/gm) ?? [];
    assert.deepEqual(pythonMethods.map(m => m.trim()), ["def __init__", "def distribute", "def describe"]);
    for (const block of [java, python]) {
      assert.ok(block.includes("cap > base"));
      for (const step of ["Step 1:", "Step 2:", "Step 3:"]) assert.ok(block.includes(step), step);
      for (let test = 1; test <= 10; test++) assert.match(block, new RegExp(`# Test ${test}:|// Test ${test}:`));
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      assert.doesNotMatch(solver, /\b(?:1000|1001|275|500|600)\b/);
    }
  });

  it("prints outputs that match the water-filling definition", () => {
    const output = code(en)[2];
    const team = ["A", "B", "C", "D", "E"];
    const caps = [100, 150, 200, 500, 600];
    const line = (names: string[], amounts: number[], total: number) =>
      `[${names.map((name, i) => `${name}=${amounts[i]}`).join(", ")}] unallocated=${total - amounts.reduce((a, b) => a + b, 0)}`;
    assert.ok(output.includes(`Test 1: ${line(team, allocate(1000, caps, team), 1000)}`));
    assert.ok(output.includes("Test 1: [A=100, B=150, C=200, D=275, E=275] unallocated=0"));
    assert.ok(output.includes(`Test 2: ${line(team, allocate(1001, caps, team), 1001)}`));
    assert.ok(output.includes("D=276, E=275"));
    assert.ok(output.includes(`Test 3: ${line(["D", "E"], allocate(551, [275, 600], ["D", "E"]), 551)}`));
    assert.ok(output.includes(`Test 4: ${line(team, allocate(10000, caps, team), 10000)}`));
    const small = ["Cal", "Zed", "Bob", "Amy"];
    assert.ok(output.includes(`Test 5: ${line(small, allocate(5, [10, 0, 10, 10], small), 5)}`));
    const cascade = ["A", "B", "C", "D"];
    assert.ok(output.includes(`Test 7: ${line(cascade, allocate(600, [50, 160, 300, 300], cascade), 600)}`));
    const names = ["adam", "Zoe", "Sam", "Sam"];
    assert.ok(output.includes(`Test 8a: ${line(names, allocate(11, [5, 5, 5, 5], names), 11)}`));
  });

  it("covers the cap == base trap, edge cases, and complexity in both languages", () => {
    for (const phrase of ["cap <= base", "cap < base", "cap >= base + 1", "Case A", "Case B", "O(N log N)",
      "O(N log N · L)", "O(N²)", "O(N log C", "long", "str.lower"])
      for (const text of [en, zh]) assert.ok(text.includes(phrase), phrase);
    assert.ok(en.includes("1001 cents") && zh.includes("1001 美分"));
  });
});
