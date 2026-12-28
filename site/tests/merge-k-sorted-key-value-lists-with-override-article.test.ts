import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "merge-k-sorted-key-value-lists-with-override";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "").replace(/^- /gm, "");

type Pair = [number, number];
const format = (pairs: Iterable<Pair>) => `[${[...pairs].map(([key, value]) => `(${key},${value})`).join(",")}]`;
// Reference model: a later write to the same key replaces the earlier one. The article merges with a heap instead.
const model = (lists: Pair[][]) => format([...new Map(lists.flat())].sort((a, b) => a[0] - b[0]));
const prompt: Pair[][] = [[[1, 70], [3, 20], [5, 30]], [[2, 40], [3, 50]], [[1, 15], [4, 80], [5, 90]]];

describe("Merge K sorted key-value lists coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Merge K Sorted Key-Value Lists with Override");
    assert.equal(metadata(zh).title, "合并 K 个有序键值链表：后面的链表覆盖前面的链表");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
    assert.equal(data.draft, false);
    assert.deepEqual(data.languages, ["java", "python"]);
    assert.equal(metadata(zh).lang, "zh-CN");
    assert.equal(metadata(zh).draft, false);
    for (const text of [en, zh]) {
      const image = metadata(text).socialImage;
      const png = readFileSync(new URL(`../public${image.src}`, import.meta.url));
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
      assert.deepEqual([image.width, image.height], [1200, 630]);
    }
  });

  it("keeps prose free of dashes, banned words, and formula phrases", () => {
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /[—–‑]|--| - /);
    assert.doesNotMatch(prose(en), /[\u3400-\u9fff]/);
    assert.doesNotMatch(prose(en), /\b(?:delv\w* into|promot\w*|leverag\w*|really|truly|unlock\w*|navigat\w*|embrac\w*|elevat\w*|revolutioni[sz]\w*|groundbreaking|game.changing|robust\w*|landscapes?|paradigms?|ecosystems?|journeys?|roadmaps?|actually|significantly|clearly|noticeably|a lot|bottom line|key takeaway|in short)\b|at the end of the day|Conclusion:|it['’]s worth noting|what['’]s important is|isn['’]t about/i);
    assert.doesNotMatch(prose(zh), /简而言之|总而言之|综上所述|总之|真正|不是[^。]*而是|赋能|抓手|生态系统|范式|旅程|路线图/);
  });

  it("keeps both languages aligned block by block with identical, English-only code", () => {
    const outline = (text: string) => body(text).replace(/```[\s\S]*?```/g, m => `CODE${m.split("\n")[0]}`)
      .trim().split(/\n\s*\n/).map(block => {
        if (block.startsWith("#")) return block.split(" ")[0];
        if (block.startsWith("<figure")) return "figure";
        if (block.startsWith("CODE")) return block;
        if (block.startsWith("|")) return `table:${block.split("\n").length}`;
        if (/^(- |\d+\. )/.test(block)) return `list:${block.split("\n").length}`;
        return "paragraph";
      });
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(code(en), code(zh));
    // The first block is the fixed k = 2 merge. The full solutions and their output follow.
    assert.deepEqual(code(en).map(block => block.split("\n")[0].slice(3)), ["java", "java", "python", "text"]);
    for (const block of code(zh)) assert.match(block, /^[\x00-\x7f]*$/);
    // The site renders only fenced math, so inline formulas are code spans. A dollar sign would show as raw text.
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /\$/);
    const formulas = (text: string) => [...new Set(body(text).match(/`O\([^`]+\)`/g))].sort();
    assert.deepEqual(formulas(en), formulas(zh));
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(m => m[1].replace("-en.svg", "")), images(zh).map(m => m[1].replace("-zh.svg", "")));
    for (const [, src, width, height] of [...images(en), ...images(zh)])
      assert.ok(read(`../public${src}`).includes(`viewBox="0 0 ${width} ${height}"`), src);
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/${slug}/${script}`, import.meta.url)), script);
  });

  it("solves any k in one method, free of sample numbers, and tests it through an instance", () => {
    const [, java, python] = code(en);
    const javaSolver = java.slice(java.indexOf("public class KWayListMerger"), java.indexOf("public static void main"));
    const pythonSolver = python.slice(python.indexOf("class KWayListMerger"), python.indexOf("if __name__"));
    assert.deepEqual([...javaSolver.matchAll(/^ {4}(?:public|private|protected|static)[^=;]*?(\w+)\([^;]*\{$/gm)].map(match => match[1]), ["merge"]);
    assert.deepEqual([...pythonSolver.matchAll(/^ {4}def (\w+)\(/gm)].map(match => match[1]), ["merge"]);
    for (const solver of [javaSolver, pythonSolver]) {
      assert.deepEqual(solver.match(/\b(?:\d{2,}|[2-9])\b/g) ?? [], []);
      assert.doesNotMatch(solver, /\bl[0-2]\b/);
      for (const label of ["--- Initialize min-heap with the head of each non-empty list ---",
        "--- Pop all nodes sharing the current minimum key and pick the highest list index ---",
        "--- Append winning pair and advance every popped list ---"])
        assert.ok(solver.includes(label), label);
    }
    for (const block of [java, python])
      for (let test = 1; test <= 7; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
    assert.ok(java.includes("Integer.compare(a.node.key, b.node.key)"));
    assert.ok(java.includes("new KWayListMerger()") && python.includes("merger = KWayListMerger()"));
  });

  it("prints outputs that match a reference model of the override rule", () => {
    const lines = [
      `Test 1: ${model(prompt)}`,
      `Test 1: l0 is still ${format(prompt[0])}`,
      `Test 2: no lists: ${model([])}`,
      `Test 2: only empty lists: ${model([[], []])}`,
      `Test 2: mixed: ${model([[], [], prompt[0], []])}`,
      `Test 3: ${model([[[2, 9], [4, 7], [8, 1]]])}`,
      `Test 4: ${model([[[7, 400]], [[7, 300]], [[7, 200]], [[7, 100]]])}`,
      `Test 5: ${model([[[-(2 ** 31), 1], [-3, 0], [0, 5]], [[-3, -8], [2 ** 31 - 1, 2]], [[-1, -4], [0, 0]]])}`,
      `Test 6: ${model([[[1, 10], [4, 40], [6, 60], [9, 90]], [[2, 21], [4, 41]], [[1, 12], [6, 62], [7, 72]], [[4, 43]],
        [[2, 24], [7, 74], [10, 104]]])}`,
      `Test 7: ${model([[[1, 10], [1, 11], [2, 20], [2, 21]], [[2, 5], [3, 30], [3, 31], [3, 32]]])}`,
    ];
    assert.equal(code(en)[3], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
    for (const text of [en, zh]) assert.ok(text.includes(`\`answer = ${model(prompt)}\``));
  });

  it("walks through the same heap states that the algorithm produces", () => {
    const next = prompt.map(() => 0);
    const heads = () => prompt.flatMap((list, i) => (next[i] < list.length ? [{ i, pair: list[next[i]] }] : []))
      .sort((a, b) => a.pair[0] - b.pair[0] || a.i - b.i);
    const pairs = (cell: string) => cell.match(/\(-?\d+,-?\d+\)/g) ?? [];
    for (const text of [en, zh]) {
      next.fill(0);
      const rows = body(text).split("\n").filter(line => /^\| [1-5] \| [1-5] \|/.test(line)).map(line => line.split(" | "));
      assert.equal(rows.length, 5);
      for (const [, curKey, popped, winner, pushed, after] of rows) {
        const group = heads().filter(({ pair }) => pair[0] === heads()[0].pair[0]);
        assert.equal(Number(curKey), group[0].pair[0]);
        assert.deepEqual(pairs(popped), group.map(({ pair }) => format([pair]).slice(1, -1)));
        const last = group[group.length - 1];
        assert.ok(winner.startsWith(`\`l${last.i}\``) && winner.endsWith(` ${last.pair[1]}`), winner);
        for (const { i } of group) next[i]++;
        assert.deepEqual(pairs(pushed), group.flatMap(({ i }) => (next[i] < prompt[i].length ? [format([prompt[i][next[i]]]).slice(1, -1)] : [])));
        assert.deepEqual(pairs(after).sort(), heads().map(({ pair }) => format([pair]).slice(1, -1)).sort());
      }
    }
  });

  it("covers the follow-ups, edge cases, and complexity in both languages", () => {
    for (const [text, a, b] of [[en, /\*\*Case A/g, /\*\*Case B/g], [zh, /\*\*情况 A/g, /\*\*情况 B/g]] as const) {
      assert.equal(text.match(a)?.length, 5);
      assert.equal(text.match(b)?.length, 5);
      for (const phrase of ["`k = 0`", "`k = 1`", "mergeTwo", "TreeMap", "RocksDB", "`listIndex`", "`elemIndex + 1`", "`iterator.next()`",
        "`Integer.compare(a, b)`", "`U <= N`", "`O(k)`", "`O(k * U)`", "`O(N log k)`", "`O(k + N log k)`", "`O(k + U)`"])
        assert.ok(text.includes(phrase), phrase);
    }
    assert.match(en, /Why a min-heap and not a max-heap\?/);
    assert.match(zh, /为什么用小根堆，不用大根堆？/);
    assert.match(en, /Divide and conquer/);
    assert.match(zh, /分治/);
  });
});
