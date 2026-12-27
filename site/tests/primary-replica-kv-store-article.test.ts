import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";

const slug = "primary-replica-kv-store";
const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const en = read(`../src/content/coding/${slug}.md`);
const zh = read(`../src/content/translations/coding/${slug}.md`);
const metadata = (text: string) => parse(text.split("---")[1]);
const body = (text: string) => text.replace(/^---\n[\s\S]*?\n---\n/, "");
const code = (text: string) => [...text.matchAll(/```[\s\S]*?```/g)].map(match => match[0]);
const prose = (text: string) => body(text).replace(/```[\s\S]*?```/g, "").replace(/`[^`]*`/g, "").replace(/<[^>]+>/g, "")
  .replace(/^\|[ |:-]+\|$/gm, "").replace(/^- /gm, "");

describe("Primary-Replica KV Store coding guide", () => {
  it("publishes an English Coding article with a Chinese translation and unnumbered titles", () => {
    const data = metadata(en);
    assert.equal(data.title, "Primary-Replica KV Store");
    assert.equal(metadata(zh).title, "主从复制 KV Store");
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
    assert.deepEqual(code(en).map(block => block.split("\n")[0].slice(3)), ["java", "python", "text"]);
    for (const block of code(zh)) assert.match(block, /^[\x00-\x7f]*$/);
    const images = (text: string) => [...text.matchAll(/<img src="([^"]+)" width="(\d+)" height="(\d+)"/g)];
    assert.equal(images(en).length, 2);
    assert.deepEqual(images(en).map(m => m[1].replace("-en.svg", "")), images(zh).map(m => m[1].replace("-zh.svg", "")));
    for (const [, src, width, height] of [...images(en), ...images(zh)])
      assert.ok(read(`../public${src}`).includes(`viewBox="0 0 ${width} ${height}"`), src);
    for (const script of ["generate.py", "render-social.mjs", "README.md"])
      assert.ok(existsSync(new URL(`../scripts/illustrations/${slug}/${script}`, import.meta.url)), script);
  });

  it("keeps the node class small, free of sample numbers, and tested through instances", () => {
    const [java, python] = code(en);
    const javaMethods = [...java.matchAll(/^ {4}(?:public|private) (?!static|record)(?:synchronized )?(?:[\w<>]+ )?(\w+)\(/gm)];
    assert.deepEqual(javaMethods.map(match => match[1]),
      ["KVNode", "get", "put", "delete", "applyReplication", "lastVersion", "entriesAfter"]);
    const node = python.slice(python.indexOf("class KVNode"), python.indexOf("if __name__"));
    assert.deepEqual([...node.matchAll(/^ {4}def (\w+)\(/gm)].map(match => match[1]),
      ["__init__", "get", "put", "delete", "apply_replication", "entries_after"]);
    for (const block of [java, python]) {
      const solver = block.slice(0, block.search(/public static void main|if __name__/));
      assert.deepEqual(solver.match(/\b(?:\d{2,}|[2-9])\b/g) ?? [], []);
      for (const label of ["--- Validate primary role and key ---", "--- Apply atomic local update (with optional CAS)",
        "--- Fan out to every replica", "--- Wait only until enough replicas acknowledge", "--- Validate replica role ---"])
        assert.ok(solver.includes(label), label);
      for (let test = 1; test <= 7; test++) assert.match(block, new RegExp(`(?:#|//) Test ${test}: `));
    }
    assert.ok(java.includes("store.compute(") && java.includes("synchronized void applyReplication"));
    assert.ok(python.includes("with key_lock:") && python.includes("with self.log_lock:"));
  });

  it("prints outputs that match a reference model of the replication rules", () => {
    // Rebuilds a replica from scratch out of the versions it has received.
    const writes: Record<number, [string, string | null]> = {};
    const view = (received: number[], key: string) => {
      const newest = Math.max(0, ...received.filter(v => writes[v][0] === key));
      return newest && writes[newest][1] !== null ? `${writes[newest][1]}@v${newest}` : "not found";
    };
    const last = (received: number[]) => { let v = 0; while (received.includes(v + 1)) v++; return v; };
    const lines: string[] = [];

    Object.assign(writes, { 1: ["cart", "apple"], 2: ["cart", "pear"], 3: ["user", "Ada"], 4: ["user", null] });
    const all = [1, 2, 3, 4];
    lines.push(...all.map(v => `Test 1: ${writes[v][1] === null ? "delete" : "put"} ${writes[v][0]}: OK v${v} acks=0`));
    const state = `cart=${view(all, "cart")} user=${view(all, "user")}`;
    lines.push(`Test 1: primary: ${state}`, ...[1, 2, 3].map(() => `Test 1: replica: ${state} lastVersion=${last(all)}`));
    lines.push(...["put", "delete"].map(call => `Test 2: ${call}: REPLICA is read-only, send writes to the PRIMARY`),
      `Test 2: replica: cart=${view(all, "cart")}`);

    Object.assign(writes, { 1: ["k", "old"], 2: ["k", "new"], 3: ["k", "late"], 4: ["k", null] });
    const received: number[] = [];
    for (const batch of [[2], [1], [4], [3], [1, 2, 3, 4]]) {
      received.push(...batch);
      lines.push(`Test 3: received [${batch.map(v => `v${v}`).join(", ")}]: k=${view(received, "k")} lastVersion=${last(received)}`);
    }

    let visible = 0, counter = 0;
    for (const [call, expected] of [["create", 0], ["update", 1], ["update", 1], ["delete", 1], ["read", 0], ["delete", 2], ["create", 0]] as const) {
      if (call === "read") { lines.push(`Test 4: stock=9@v${visible}`); continue; }
      const matches = expected === visible;
      if (matches) visible = call === "delete" ? (counter++, 0) : ++counter;
      lines.push(`Test 4: ${call}, expect ${expected}: ${matches ? `OK v${counter} acks=0` : `VERSION_CONFLICT current=v${visible}`}`);
    }

    Object.assign(writes, { 1: ["config", "A"], 2: ["config", "B"], 3: ["flag", "on"] });
    const online = [[1, 2, 3], [1, 3], [3]]; // The versions that each replica was online for.
    for (const [v, label] of [[1, "one offline"], [2, "two offline"], [3, "all online"]] as const) {
      const acks = Math.min(2, online.filter(versions => versions.includes(v)).length);
      lines.push(`Test 5: ${label}: ${acks < 2 ? "UNDER_REPLICATED" : "OK"} v${v} acks=${acks}`);
    }
    for (const [stage, replicas] of [["before", online], ["after", online.map(() => [1, 2, 3])]] as const)
      for (const versions of replicas)
        lines.push(`Test 5: ${stage} catch-up: config=${view(versions, "config")} flag=${view(versions, "flag")} lastVersion=${last(versions)}`);

    const [puts, increments] = [8 * 100, 8 * 50];
    lines.push(`Test 6: distinctVersions=${puts} orderedClients=8 hotVersion=${puts}`,
      `Test 6: increments=${increments} counter=${increments}@v${puts + increments}`,
      `Test 6: lastVersion=${puts + increments} matchingReplicas=3`,
      ...[-1, 4].map(acks => `Test 7: requiredAcks=${acks}: requiredAcks must be between 0 and the replica count`),
      "Test 7: empty key: key is required");
    assert.equal(code(en)[2], `\`\`\`text\n${lines.join("\n")}\n\`\`\``);
  });

  it("covers the follow-ups, edge cases, and complexity in both languages", () => {
    for (const text of [en, zh]) {
      assert.equal(text.match(/\*\*Case A/g)?.length, 6);
      assert.equal(text.match(/\*\*Case B/g)?.length, 6);
      for (const phrase of ["floor((R + 1) / 2)", "UNDER_REPLICATED", "VERSION_CONFLICT", "tombstone", "hinted handoff", "minVersion",
        "likes#0", "LWW", "CAS", "WAL", "syncFrom", "`O(1)`", "`O(R)`", "`O(C)`", "`O(K + L)`", "`O((R + 1) * (K + L))`"])
        assert.ok(text.includes(phrase), phrase);
    }
  });
});
