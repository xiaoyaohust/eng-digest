import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "rate-limiter-algorithms";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "").replace(/^- /gm, "");

// Reference models, written apart from the article's code. Tokens are counted in thousandths, so all values are exact.
const tokenBucket = (capacity: number, milliTokensPerMs: number) => {
  let tokens = capacity * 1000, last: number | undefined;
  return (now: number) => {
    const elapsed = last === undefined ? 0 : Math.max(0, now - last);
    last = Math.max(last ?? now, now);
    const available = tokens = Math.min(capacity * 1000, tokens + elapsed * milliTokensPerMs);
    const pass = available >= 1000;
    if (pass) tokens -= 1000;
    return { value: available / 1000, pass, tokens: tokens / 1000 };
  };
};
const slidingLog = (limit: number, windowMs: number) => {
  const accepted: number[] = [];
  return (now: number) => {
    const time = Math.max(now, ...accepted);
    const value = accepted.filter(t => time - t < windowMs).length;
    if (value < limit) accepted.push(time);
    return { value, pass: value < limit };
  };
};
const fixedWindow = (limit: number, windowMs: number) => {
  const counts = new Map<number, number>();
  return (now: number) => {
    const id = Math.floor(now / windowMs), value = counts.get(id) ?? 0;
    if (value < limit) counts.set(id, value + 1);
    return { value, pass: value < limit };
  };
};
const replay = (allow: (now: number) => { pass: boolean }, ...times: number[]) =>
  `[${times.map(time => `${time} ${allow(time).pass ? "ALLOW" : "REJECT"}`).join(", ")}]`;

describe("Rate limiter coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Rate Limiter: Token Bucket, Sliding Window, and Scaling Out");
    assert.equal(metadata(zh).title, "限流器：令牌桶、滑动窗口与多机扩展");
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
    // The fixed-number version comes first. Each limiter then has Java, Python, and the shared output.
    assert.deepEqual(code(en).map(block => block.split("\n")[0].slice(3)), ["java", "java", "python", "text", "java", "python", "text"]);
    for (const block of code(zh)) assert.match(block, /^[\x00-\x7f]*$/);
    // The site renders only fenced math, so inline formulas are code spans. A dollar sign would show as raw text.
    for (const text of [en, zh]) assert.doesNotMatch(prose(text), /\$/);
    const spans = (text: string) => [...new Set(body(text).replace(/```[\s\S]*?```/g, "").match(/`[^`]+`/g))].sort();
    assert.deepEqual(spans(en), spans(zh));
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(m => m[1].replace("-en.svg", "")), images(zh).map(m => m[1].replace("-zh.svg", "")));
    for (const [, src, width, height] of [...images(en), ...images(zh)])
      assert.ok(read(`../public${src}`).includes(`viewBox="0 0 ${width} ${height}"`), src);
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/${slug}/${script}`, import.meta.url)), script);
  });

  it("uses one method per limiter, no hardcoded limits, and tests through instances", () => {
    const [, java, python, , javaLog, pythonLog] = code(en);
    for (const [block, name, tests] of [[java, "TokenBucketRateLimiter", 7], [python, "TokenBucketRateLimiter", 7],
      [javaLog, "SlidingWindowRateLimiter", 4], [pythonLog, "SlidingWindowRateLimiter", 4]] as const) {
      const isJava = block.startsWith("```java");
      const solver = block.slice(block.indexOf(`class ${name}`), block.indexOf(isJava ? "public class" : "def replay"));
      const methods = isJava ? [...solver.matchAll(/^ {4}(?!private)[\w ]*?(\w+)\([^;]*\{$/gm)] : [...solver.matchAll(/^ {4}def (\w+)\(/gm)];
      assert.deepEqual(methods.map(match => match[1]), [isJava ? name : "__init__", "allow"]);
      // Only the ms per second conversion remains, as a named constant.
      const numbers = solver.replace(/MS_PER_SECOND = 1000\.0/, "").match(/\b\d+(?:\.\d+)?\b/g) ?? [];
      assert.ok(numbers.every(number => number === "0" || number === "1"), numbers.join());
      assert.ok((solver.match(/(?:\/\/|#) --- .+ ---$/gm) ?? []).length === 3);
      for (let test = 1; test <= tests; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
      assert.match(block.slice(block.indexOf(isJava ? "void main" : "if __name__")), new RegExp(`= (?:new )?${name}\\(`));
    }
    for (const block of [java, python])
      for (const label of ["Look up or initialize bucket state for this key", "Lazily refill tokens based on elapsed time",
        "Consume token if available and update state"]) assert.ok(block.includes(`--- ${label} ---`), label);
  });

  it("prints outputs that match the reference models", () => {
    const shared = tokenBucket(3, 1), hour = 3600000;
    const bucketError = "capacity and refill rate must be positive and finite", logError = "limit and window size must be positive";
    const large = tokenBucket(100, 100);
    const lines = [
      `Test 1: ${replay(shared, 0, 0, 0, 0)}`,
      `Test 2: ${replay(shared, 500, 1000, 1000)}`,
      `Test 2: polled: ${replay(tokenBucket(1, 1), ...Array.from({ length: 11 }, (_, i) => i * 100))}`,
      `Test 3: ${replay(shared, hour, hour, hour, hour)}`,
      `Test 4: user-a: ${replay(shared, hour)}`,
      `Test 4: user-b: ${replay(tokenBucket(3, 1), hour)}`,
      `Test 5: ${replay(tokenBucket(2, 1), 10000, 4000, 4000, 10500, 11000, 11000)}`,
      `Test 6: 2.5/s: ${replay(tokenBucket(5, 2.5), 0, 0, 0, 0, 0, 0, 399, 400)}`,
      `Test 6: 0.5/s: ${replay(tokenBucket(1, 0.5), 0, 1999, 2000)}`,
      `Test 6: 100/s: allowed ${Array.from({ length: 150 }, () => large(0)).filter(({ pass }) => pass).length} of 150 requests at 0 ms`,
      ...["capacity=0, rate=1.0", "capacity=-5, rate=1.0", "capacity=3, rate=0.0", "capacity=3, rate=-1.0"].map(c => `Test 7: ${c}: ${bucketError}`),
    ];
    assert.equal(code(en)[3], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
    const logLines = [
      `Test 1: ${replay(slidingLog(3, 1000), 700, 800, 900, 1000, 1100, 1200, 1699, 1700)}`,
      `Test 2: ${replay(slidingLog(3, 1000), 1700)}`,
      `Test 3: ${replay(slidingLog(2, 250), 500, 200, 600, 749, 750)}`,
      ...["limit=0, window=1000", "limit=3, window=0"].map(c => `Test 4: ${c}: ${logError}`),
    ];
    assert.equal(code(en)[6], `\`\`\`text\n${logLines.join("\n")}\n\`\`\``);
  });

  it("shows computed values in the comparison and walkthrough tables", () => {
    for (const [text, pass, reject, comma] of [[en, "pass", "reject", ", "], [zh, "放行", "拒绝", "，"]] as const) {
      const cells = (pattern: RegExp) => body(text).split("\n").filter(line => pattern.test(line)).map(line => line.slice(2, -2).split(" | "));
      const cell = (value: string, ok: boolean) => `${value}${comma}${ok ? pass : reject}`;
      const fixed = fixedWindow(3, 1000), log = slidingLog(3, 1000), bucket = tokenBucket(3, 3);
      const comparison = cells(/^\| \d+ ms \|/);
      assert.equal(comparison.length, 7);
      for (const [time, ...values] of comparison) {
        const now = parseInt(time), [f, s, t] = [fixed(now), log(now), bucket(now)];
        assert.deepEqual(values, [cell(`${f.value}`, f.pass), cell(`${s.value}`, s.pass), cell(t.value.toFixed(1), t.pass),
          cell((3 - t.value).toFixed(1), t.pass)], time);
      }
      const walk = tokenBucket(3, 1), steps = cells(/^\| \d+ \|/);
      assert.equal(steps.length, 9);
      let saved = 0, savedTokens = 3;
      for (const [i, [time, elapsed, available, decision, tokens, last]] of steps.entries()) {
        const now = Number(time), step = walk(now);
        if (i > 0) assert.equal(Number(elapsed), now - saved);
        if (step.pass) [saved, savedTokens] = [now, step.tokens];
        assert.deepEqual([available, decision, tokens, last],
          [step.value.toFixed(1), step.pass ? pass : reject, savedTokens.toFixed(1), `${saved}`], `row ${i}`);
      }
    }
  });

  it("covers the follow-ups, edge cases, and complexity in both languages", () => {
    for (const [text, a, b] of [[en, /\*\*Case A/g, /\*\*Case B/g], [zh, /\*\*情况 A/g, /\*\*情况 B/g]] as const) {
      assert.equal(text.match(a)?.length, 6);
      assert.equal(text.match(b)?.length, 6);
      for (const phrase of ["`nowMs / windowSizeMs`", "`2 * limit`", "`capacity - tokens`", "`80 * 0.75 + 30 = 90`", "`initialTokens`",
        "`System.nanoTime()`", "`time.monotonic()`", "`IllegalArgumentException`", "`ValueError`", "`available < cost`",
        "`ConcurrentHashMap.compute(key, ...)`", "`hash(key) % n`", "`O(1)`", "`O(K)`", "`O(L)`", "`O(K * L)`", "TTL", "LRU", "Lua",
        "round-robin", "fail open", "fail closed", "sidecar"])
        assert.ok(text.includes(phrase), phrase);
    }
    assert.match(en, /Three advantages:[\s\S]*Four problems/);
    assert.match(zh, /三个优点：[\s\S]*有四个问题/);
  });
});
