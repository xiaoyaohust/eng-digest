import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "thread-safe-hashmap-path-store";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "").replace(/^- /gm, "");

describe("Thread-safe HashMap path store coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Thread-Safe HashMap Path Store at Scale");
    assert.equal(metadata(zh).title, "线程安全的 HashMap 路径存储：多线程与大数据量");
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
    // The first block is the short check-then-act bug. The full solutions and their output follow.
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

  it("keeps the store at three methods, free of sample numbers, and tested through instances", () => {
    const [, java, python] = code(en);
    const javaMethods = [...java.matchAll(/^ {4}(?:public|private|protected)? ?(?:static )?(?:[\w<>]+ )?(\w+)\([^;]*\{$/gm)];
    assert.deepEqual(javaMethods.map(match => match[1]), ["ConcurrentPathStore", "createPath", "get", "size", "main"]);
    const store = python.slice(python.indexOf("class ConcurrentPathStore"), python.indexOf("if __name__"));
    assert.deepEqual([...store.matchAll(/^ {4}def (\w+)\(/gm)].map(match => match[1]),
      ["__init__", "create_path", "get", "size"]);
    for (const block of [java, python]) {
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      assert.deepEqual(solver.match(/\b(?:\d{2,}|[2-9])\b/g) ?? [], []);
      assert.doesNotMatch(solver, /["']\/["']/);
      for (const label of ["--- Validate path format ---", "--- Resolve parent path and acquire stripe lock ---",
        "--- Verify parent existence and insert atomically ---"])
        assert.ok(solver.includes(label), label);
      for (let test = 1; test <= 7; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
    }
    assert.ok(java.includes("synchronized (stripes[") && java.includes("values.putIfAbsent(path, value) == null"));
    assert.ok(python.includes("with self._stripes["));
  });

  it("prints outputs that match a reference model of the path rules", () => {
    // Splits the path into names, unlike the scan in the article.
    const model = (delimiter: string) => {
      const stored = new Map<string, number>();
      return {
        create(path: string, value: number) {
          const names = path.split(delimiter);
          if (names.shift() !== "" || names.length === 0 || names.includes("") || stored.has(path)) return false;
          const parent = names.slice(0, -1).map(name => delimiter + name).join("");
          if (parent && !stored.has(parent)) return false;
          stored.set(path, value);
          return true;
        },
        get: (path: string) => stored.get(path) ?? "not found",
        size: () => stored.size,
      };
    };
    const lines: string[] = [];
    const basic = model("/");
    for (const [path, value] of [["/a", 1], ["/a/b", 2], ["/x/y", 3], ["/a", 9]] as const)
      lines.push(`Test 1: create ${path} = ${value}: ${basic.create(path, value)}`);
    lines.push(...["/a", "/a/b", "/x/y"].map(path => `Test 1: get ${path}: ${basic.get(path)}`), `Test 1: size=${basic.size()}`);
    for (const path of ["", "a/b", "/", "/a/", "/a//b"])
      lines.push(`Test 2: create "${path}": ${basic.create(path, 7)}, get: ${basic.get(path)}`);
    lines.push(`Test 2: size=${basic.size()}`);

    const [dotted, doubleColon] = [model("."), model("::")];
    for (const [path, value] of [[".com", 10], [".com.shop", 20], [".com..shop", 30], ["/com", 40]] as const)
      lines.push(`Test 3: create ${path} = ${value}: ${dotted.create(path, value)}`);
    lines.push(`Test 3: get .com.shop: ${dotted.get(".com.shop")}`);
    for (const [path, value] of [["::std", 50], ["::std::map", 60]] as const)
      lines.push(`Test 3: create ${path} = ${value}: ${doubleColon.create(path, value)}`);
    lines.push(`Test 3: size=${dotted.size()} and ${doubleColon.size()}`);

    lines.push("Test 4: rounds=1000 oneWinner=1000 winnerValueKept=1000", `Test 5: created=${8 * 251} size=${8 * 251}`);
    const bulk = model("/");
    for (let directory = 0; directory < 100; directory++) bulk.create(`/bulk${directory}`, directory);
    let created = 0;
    for (let file = 0; file < 20000; file++) created += Number(bulk.create(`/bulk${file % 100}/file${file}`, file));
    lines.push(`Test 6: created=${created} size=${bulk.size()} correctValues=${created}`);
    lines.push(...["/bulk0/file0", "/bulk99/file19999", "/bulk0/file20000"].map(path => `Test 6: get ${path}: ${bulk.get(path)}`));
    lines.push("Test 7: initialCapacity must be positive", "Test 7: stripeCount must be positive", "Test 7: delimiter must not be empty");
    assert.equal(code(en)[3], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
  });

  it("covers the follow-ups, edge cases, and complexity in both languages", () => {
    for (const text of [en, zh]) {
      assert.equal(text.match(/\*\*Case A/g)?.length, 6);
      assert.equal(text.match(/\*\*Case B/g)?.length, 6);
      for (const phrase of ["check-then-act", "putIfAbsent", "`synchronized`", "deletePath", "mkdir -p", "upsert", "linearizability",
        "PYTHONHASHSEED", "IllegalArgumentException", "ValueError", "initialCapacity", "RocksDB", "/tmp", "`O(L)`", "`O(log k)`",
        "`O(log N)`", "`O(N * L + S)`", "`O(N * M)`"])
        assert.ok(text.includes(phrase), phrase);
      assert.match(text, /trie/i);
    }
  });
});
