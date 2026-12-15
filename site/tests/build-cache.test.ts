import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { cardFingerprint, planCardWork } from "../scripts/lib/social-card-cache.mjs";
import {
  createDiagramCache,
  diagramCacheKey,
  pageKeyForFile,
  pagePrefix,
  readDiagramCache,
  rewritePrefix,
  stablePrefix,
  writeDiagramCache,
} from "../src/lib/mermaidCache.mjs";

describe("social card cache", () => {
  it("skips cards whose fingerprint and file are unchanged and drops orphans", () => {
    const cards = [
      { relative: "ai/one.png", fingerprint: "a" },
      { relative: "ai/two.png", fingerprint: "b" },
    ];
    const plan = planCardWork(cards, { "ai/one.png": "a", "ai/gone.png": "z" }, new Set(["ai/one.png", "ai/gone.png"]));
    assert.deepEqual(plan.fresh.map((card) => card.relative), ["ai/one.png"]);
    assert.deepEqual(plan.stale.map((card) => card.relative), ["ai/two.png"]);
    assert.deepEqual(plan.orphans, ["ai/gone.png"]);
    assert.equal(plan.nextManifest["ai/two.png"], "b");
  });

  it("treats a matching fingerprint with a missing file as stale", () => {
    const plan = planCardWork([{ relative: "ai/one.png", fingerprint: "a" }], { "ai/one.png": "a" }, new Set());
    assert.equal(plan.stale.length, 1);
    assert.equal(plan.fresh.length, 0);
  });

  it("changes the fingerprint when drawn text changes", () => {
    const base = { layout: "1", title: "Same" };
    assert.equal(cardFingerprint(base), cardFingerprint({ layout: "1", title: "Same" }));
    assert.notEqual(cardFingerprint(base), cardFingerprint({ ...base, title: "Different" }));
  });
});

describe("mermaid diagram cache", () => {
  const theme = { themeName: "light", mermaidTheme: "default", fontFamily: "arial", mermaidVersion: "11" };

  it("rewrites a cached prefix to a page-local prefix", () => {
    const key = diagramCacheKey({ ...theme, source: "flowchart LR\nA-->B" });
    const svg = rewritePrefix(`<svg id="${stablePrefix(key)}-0"><style>#${stablePrefix(key)}-0{}</style></svg>`, stablePrefix(key), pagePrefix("abcd1234", 2, "light"));
    assert.match(svg, /id="mmdpabcd1234i2light-0"/);
    assert.equal(svg.includes(stablePrefix(key)), false);
  });

  it("renders each source once and reuses the disk cache", async () => {
    const directory = await mkdtemp(path.join(tmpdir(), "mermaid-cache-"));
    const cache = createDiagramCache({
      readCache: (key: string) => readDiagramCache(directory, key),
      writeCache: (key: string, value: { svg: string; width: number; height?: number }) => writeDiagramCache(directory, key, value),
    });
    let calls = 0;
    const renderBatch = async (sources: string[], prefix: string) => {
      calls += 1;
      await new Promise((resolve) => setTimeout(resolve, 20));
      return sources.map((source, index) => ({
        status: "fulfilled" as const,
        value: { svg: `<svg id="${prefix}-${index}">${source}</svg>`, width: 40 + index },
      }));
    };
    const first = cache.render({ sources: ["A", "A"], ...theme, renderBatch });
    const second = cache.render({ sources: ["A"], ...theme, renderBatch });
    const [left, right] = await Promise.all([first, second]);
    assert.equal(calls, 1);
    assert.equal(left[0].svg, left[1].svg);
    assert.equal(right[0].svg, left[0].svg);
    assert.match(left[0].svg, /^<svg id="mmdc[0-9a-f]{16}">A<\/svg>$/);
    const key = diagramCacheKey({ ...theme, source: "A" });
    assert.equal(JSON.parse(await readFile(path.join(directory, `${key}.json`), "utf8")).width, 40);

    const again = createDiagramCache({
      readCache: (key: string) => readDiagramCache(directory, key),
      writeCache: (key: string, value: { svg: string; width: number; height?: number }) => writeDiagramCache(directory, key, value),
    });
    const cached = await again.render({ sources: ["A"], ...theme, renderBatch });
    assert.equal(calls, 1);
    assert.equal(cached[0].width, 40);
  });

  it("includes playwright version and platform in the cache key and caches diagram height", async () => {
    const base = { ...theme, source: "flowchart LR\nA-->B", playwrightVersion: "1.63.0", platform: "linux" };
    assert.notEqual(diagramCacheKey(base), diagramCacheKey({ ...base, playwrightVersion: "1.64.0" }));
    assert.notEqual(diagramCacheKey(base), diagramCacheKey({ ...base, platform: "darwin" }));

    const directory = await mkdtemp(path.join(tmpdir(), "mermaid-cache-height-"));
    const cache = createDiagramCache({
      readCache: (key: string) => readDiagramCache(directory, key),
      writeCache: (key: string, value: { svg: string; width: number; height?: number }) => writeDiagramCache(directory, key, value),
    });
    const [rendered] = await cache.render({
      sources: [base.source],
      ...theme,
      playwrightVersion: base.playwrightVersion,
      platform: base.platform,
      renderBatch: async (_sources: string[], prefix: string) => [{
        status: "fulfilled" as const,
        value: { svg: `<svg id="${prefix}-0" viewBox="0 0 320 180"></svg>`, width: 320, height: 180 },
      }],
    });
    assert.equal(rendered.height, 180);
    const key = diagramCacheKey(base);
    assert.equal((await readDiagramCache(directory, key))?.height, 180);
  });

  it("produces distinct page keys for identical diagrams in different source files", () => {
    const sources = ["flowchart LR\nA-->B"];
    const enKey = pageKeyForFile("src/content/system-design/demo.md", sources);
    const zhKey = pageKeyForFile("src/content/translations/system-design/demo.md", sources);
    assert.notEqual(enKey, zhKey);
  });
});
