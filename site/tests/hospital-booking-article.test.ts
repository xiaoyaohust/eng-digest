import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "hospital-appointment-booking-api";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "").replace(/^- /gm, "");

// Reference booking model that scans a set of taken slots, used to check the published outputs.
function model(startMinute: number, endMinute: number, slotMinutes: number) {
  const taken = new Map<string, Set<number>>();
  const clock = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  return (doctor: string, day: string) => {
    const key = `${doctor}|${day}`;
    if (!taken.has(key)) taken.set(key, new Set());
    for (let slot = 0, start = startMinute; start + slotMinutes <= endMinute; slot++, start += slotMinutes) {
      if (taken.get(key)!.has(slot)) continue;
      taken.get(key)!.add(slot);
      return `${doctor} ${day} slot ${slot} ${clock(start)}-${clock(start + slotMinutes)}`;
    }
    return `NO_AVAILABILITY: No available slot for doctor ${doctor} on ${day}`;
  };
}

describe("Hospital Appointment Booking API coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Hospital Appointment Booking API");
    assert.equal(metadata(zh).title, "医院预约 API");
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
    assert.deepEqual(code(en).map(block => block.split("\n")[0].slice(3)), ["json", "json", "json", "java", "python", "text"]);
    for (const block of code(zh)) assert.match(block, /^[\x00-\x7f]*$/);
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(m => m[1].replace("-en.svg", "")), images(zh).map(m => m[1].replace("-zh.svg", "")));
    for (const [, src, width, height] of [...images(en), ...images(zh)])
      assert.ok(read(`../public${src}`).includes(`viewBox="0 0 ${width} ${height}"`), src);
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/${slug}/${script}`, import.meta.url)), script);
  });

  it("keeps the solver small, free of sample numbers, and tested through instances", () => {
    const [, , , java, python] = code(en);
    const javaMethods = [...java.matchAll(/^ {4}(?:public|private) (?!static|record)(?:[\w<>]+ )?(\w+)\(/gm)];
    assert.deepEqual(javaMethods.map(match => match[1]), ["HospitalAppointmentService", "bookFirstAvailable"]);
    const service = python.slice(python.indexOf("class HospitalAppointmentService"));
    assert.deepEqual([...service.matchAll(/^ {4}def (\w+)\(/gm)].map(match => match[1]), ["__init__", "book_first_available"]);
    for (const block of [java, python]) {
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      assert.deepEqual(solver.match(/\b(?:\d{2,}|[2-9])\b/g) ?? [], []);
      for (const label of ["--- Validate the request ---", "--- Find or create the schedule", "--- Book the earliest slot", "--- Convert the slot index"])
        assert.ok(solver.includes(label), label);
      for (const label of ["1", "2", "3", "4", "5a", "5b", "5c", "6"]) assert.match(block, new RegExp(`(?:#|//) Test ${label}: `));
    }
    assert.ok(java.includes("synchronized int bookNext") && java.includes("schedules.computeIfAbsent("));
    assert.ok(python.includes("with self.lock:") && python.includes("with self.registry_lock:"));
  });

  it("prints outputs that match the reference model", () => {
    const [mon, tue] = ["2026-03-02", "2026-03-03"];
    const hospital = model(540, 1020, 15), clinic = model(600, 660, 20), short = model(540, 580, 15);
    const fullDay = () => Array.from({ length: 33 }, () => hospital("D0003", mon));
    const lines = [
      ...[1, 2, 3].map(() => `Test 1: ${hospital("D0001", mon)}`),
      `Test 2a: ${hospital("D0002", mon)}`, `Test 2b: ${hospital("D0001", tue)}`, `Test 2c: ${hospital("D0001", mon)}`,
      ...fullDay().slice(31).map((line, i) => `Test 3: call ${32 + i}: ${line}`),
      ...[1, 2, 3, 4].map(() => `Test 4: ${clinic("C1", mon)}`),
      "Test 4: UNKNOWN_DOCTOR: Doctor D0001 does not exist",
      "Test 5a: INVALID_REQUEST: doctorId and date are required",
      "Test 5a: INVALID_REQUEST: doctorId and date are required",
      ...[1, 2, 3].map(() => `Test 5b: ${short("ANY", mon)}`),
      "Test 5c: workEnd must be after workStart on the same day",
      "Test 5c: slotMinutes must be positive",
      "Test 5c: the shift is shorter than one slot",
      "Test 6: booked=32 distinct=32 rejected=68",
    ];
    assert.equal(code(en)[5], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
  });

  it("covers the edge cases and both complexity views in both languages", () => {
    for (const text of [en, zh]) {
      assert.equal(text.match(/\*\*Case A/g)?.length, 5);
      assert.equal(text.match(/\*\*Case B/g)?.length, 5);
      for (const phrase of ["409 Conflict", "numberOfTrailingZeros(~mask)", "BitSet", "TreeSet", "Clock", "Idempotency-Key",
        "`O(1)`", "`O(S)`", "`O(K + M)`", "`O(K * S + M)`", "11,680,000"])
        assert.ok(text.includes(phrase), phrase);
    }
  });
});
