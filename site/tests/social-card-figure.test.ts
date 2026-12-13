import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { describe, it } from "node:test";
import YAML from "yaml";
import { bodyDiagrams, bodyImages, diagramLayouts, mostLegible, pickCover } from "../scripts/lib/social-card-figure.mjs";

const english = `---
title: "A"
---
<figure><a href="/x/full.webp"><img src="/x/photo.webp" width="10" alt="p" /></a></figure>

![Map](/x/map-en.svg)

\`\`\`html
<img src="/x/example-in-code.png" />
\`\`\`

\`\`\`mermaid
flowchart LR
A --> B
\`\`\`
`;
const chinese = english.replace("map-en", "map-zh");

describe("social card figures", () => {
  it("reads figures and diagrams in order and skips code samples", () => {
    assert.deepEqual(bodyImages(english), ["/x/photo.webp", "/x/map-en.svg"]);
    assert.deepEqual(bodyDiagrams(english), ["flowchart LR\nA --> B"]);
  });

  it("defaults to the first image and keeps diagrams whole", () => {
    assert.deepEqual(pickCover(english, undefined), { src: "/x/photo.webp", crop: [0, 0, 1, 1], fit: "cover" });
    assert.equal(pickCover(english, { src: "/x/map-en.svg" })?.fit, "contain");
    assert.equal(pickCover("---\ntitle: A\n---\nText only", undefined), undefined);
  });

  it("uses the translated version of the chosen figure", () => {
    const cover = { src: "/x/map-en.svg", crop: [0, 0.2, 1, 0.8] };
    assert.deepEqual(pickCover(english, cover, chinese), { src: "/x/map-zh.svg", crop: cover.crop, fit: "contain" });
    assert.equal(pickCover(english, cover, "No figures here")?.src, "/x/map-en.svg");
  });

  it("rejects a cover that is not in the article", () => {
    assert.throws(() => pickCover(english, { src: "/x/elsewhere.webp" }), /used in the article body/);
  });

  it("offers flowcharts in both directions and prefers the most legible diagram", () => {
    assert.deepEqual(diagramLayouts("flowchart LR\nA --> B"), ["flowchart LR\nA --> B", "flowchart TB\nA --> B"]);
    assert.deepEqual(diagramLayouts("sequenceDiagram\nA->>B: hi"), ["sequenceDiagram\nA->>B: hi"]);
    const frame = { width: 700, height: 560 };
    assert.equal(mostLegible([{ width: 2000, height: 300 }, { width: 600, height: 500 }, { width: 200, height: 900 }], frame), 1);
    assert.equal(mostLegible([{ width: 400, height: 300 }, { width: 100, height: 80 }], frame), 0);
  });

  it("resolves every published article's chosen cover to a real file, in both languages", () => {
    const root = new URL("../src/content/", import.meta.url);
    const site = new URL("../public", import.meta.url);
    let covers = 0;
    for (const collection of ["system-design", "coding", "field-notes", "science", "ai", "personal"]) {
      for (const name of readdirSync(new URL(`${collection}/`, root)).filter((file) => /\.mdx?$/.test(file))) {
        const source = readFileSync(new URL(`${collection}/${name}`, root), "utf8");
        const data = YAML.parse(source.match(/^---\n([\s\S]*?)\n---/)![1]);
        if (!data.socialCover) continue;
        covers += 1;
        const translation = new URL(`translations/${collection}/${name}`, root);
        const translated = existsSync(translation) ? readFileSync(translation, "utf8") : undefined;
        for (const version of [undefined, translated]) {
          const { src } = pickCover(source, data.socialCover, version)!;
          assert.ok(existsSync(site.pathname + src), `${name}: ${src}`);
        }
      }
    }
    assert.ok(covers > 0);
  });
});
