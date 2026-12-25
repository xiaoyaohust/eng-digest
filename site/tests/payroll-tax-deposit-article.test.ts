import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "payroll-tax-deposit-scheduling";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "");

type Payroll = [payDate: string, cents: number];
const DAY = 86_400_000;

// Reference scheduler that walks forward one day at a time, used to check the published outputs.
function schedule(kind: "monthly" | "semiweekly", payrolls: Payroll[]) {
  const totals = new Map<string, number>();
  for (const [payDate, cents] of payrolls) {
    if (cents === 0) continue;
    const paid = new Date(`${payDate}T00:00:00Z`);
    const target = [3, 4, 5].includes(paid.getUTCDay()) ? 3 : 5;
    let due = new Date(paid.getTime() + DAY);
    const reached = () => kind === "monthly"
      ? due.getUTCMonth() !== paid.getUTCMonth() && due.getUTCDate() === 15
      : due.getUTCDay() === target;
    while (!reached()) due = new Date(due.getTime() + DAY);
    const key = due.toISOString().slice(0, 10);
    totals.set(key, (totals.get(key) ?? 0) + cents);
  }
  return `[${[...totals].sort().map(([due, cents]) => `${due}=${(cents / 100).toFixed(2)}`).join(", ")}]`;
}

describe("Payroll Tax Deposit Scheduling coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Payroll Tax Deposit Scheduling");
    assert.equal(metadata(zh).title, "Payroll 税款存款排期");
    for (const title of [data.title, metadata(zh).title])
      assert.doesNotMatch(title, /chapter|section|part\s*\d|\d+\.\d+|第.+[章节篇]|^\s*\d/i);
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
        if (block.startsWith("|")) return `table:${block.split("\n").length}`;
        if (/^(- |\d+\. )/.test(block)) return `list:${block.split("\n").length}`;
        return "paragraph";
      });
    assert.deepEqual(outline(en), outline(zh));
    assert.deepEqual(code(en), code(zh));
    assert.equal(code(en).length, 3);
    for (const block of code(zh)) assert.doesNotMatch(block, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/);
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)"/g)].map(match => match[1]);
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(src => src.replace("-en.svg", "")), images(zh).map(src => src.replace("-zh.svg", "")));
    for (const src of [...images(en), ...images(zh)]) assert.ok(existsSync(new URL(`../public${src}`, import.meta.url)), src);
  });

  it("keeps each solver to two generic instance methods and comments every test", () => {
    const [java, python] = code(en);
    const javaMethods = [...java.matchAll(/^ {4}(?:public|private) (?!static|record|enum)[\w<>]+ (\w+)\(/gm)];
    assert.deepEqual(javaMethods.map(match => match[1]), ["scheduleDeposits", "dueDateFor"]);
    const solverClass = python.slice(python.indexOf("class PayrollDepositScheduler"));
    const pythonMethods = [...solverClass.matchAll(/^ {4}def (\w+)\(self/gm)];
    assert.deepEqual(pythonMethods.map(match => match[1]), ["schedule_deposits", "_due_date_for"]);
    assert.ok(java.includes("new PayrollDepositScheduler()") && python.includes("scheduler = PayrollDepositScheduler()"));
    for (const block of [java, python]) {
      for (let test = 1; test <= 10; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      // 15 is the monthly due day, and 12 is the number of months in the Python year rollover.
      assert.deepEqual((solver.match(/\b\d{2,}\b/g) ?? []).filter(n => n !== "15" && n !== "12"), []);
      for (const label of ["Block 1:", "Block 2:", "Block 3:"]) assert.ok(solver.includes(label), label);
      assert.doesNotMatch(block, /\b(?:double|float)\b/);
    }
    assert.ok(java.includes("TemporalAdjusters.next(target)"));
    assert.ok(python.includes("(target - weekday - 1) % 7 + 1"));
  });

  it("prints outputs that match the reference scheduler", () => {
    const december: Payroll[] = [["2026-12-30", 50000]];
    const lines = [
      `Test 1: ${schedule("monthly", [["2026-02-03", 10000], ["2026-02-20", 30000], ["2026-03-05", 5000]])}`,
      `Test 2: ${schedule("semiweekly", [["2026-01-06", 10000], ["2026-01-07", 20000], ["2026-01-09", 30000], ["2026-01-12", 15000]])}`,
      `Test 3: ${schedule("semiweekly", [["2026-03-04", 8025]])}`,
      `Test 4: ${schedule("semiweekly", [["2026-03-07", 6000], ["2026-03-08", 4050]])}`,
      `Test 5a: ${schedule("monthly", december)}`,
      `Test 5b: ${schedule("semiweekly", december)}`,
      `Test 6: ${schedule("monthly", [])}`,
      `Test 7: ${schedule("monthly", [["2026-04-10", 0], ["2026-05-08", 7550], ["2026-05-22", 0]])}`,
      `Test 8: ${schedule("semiweekly", [["2026-01-12", 15000], ["2026-01-09", 30000], ["2026-01-07", 20000]])}`,
      `Test 9: ${schedule("monthly", [["2026-06-01", 10], ["2026-06-02", 20]])}`,
      "Test 10: error: invalid payroll at index 0",
    ];
    assert.equal(code(en)[2], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
    assert.ok(lines[1].endsWith("[2026-01-09=100.00, 2026-01-14=500.00, 2026-01-16=150.00]"));
  });

  it("covers the edge cases and both complexity views in both languages", () => {
    for (const text of [en, zh]) {
      assert.equal(text.match(/\*\*Case A/g)?.length, 4);
      assert.equal(text.match(/\*\*Case B/g)?.length, 4);
      for (const phrase of ["$100,000", "lookback period", "nextOrSame", "TreeMap", "BigDecimal", "Decimal",
        "`O(n + k log k)`", "`O(n log k)`", "`O(k)`"])
        assert.ok(text.includes(phrase), phrase);
    }
  });
});
