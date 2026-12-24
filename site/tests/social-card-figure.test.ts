import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { describe, it } from "node:test";
import YAML from "yaml";
import { bodyFigures, diagramLayouts, mostLegible, pickCover, pickDiagrams } from "../scripts/lib/social-card-figure.mjs";
import { embedCjkFont } from "../scripts/lib/social-card-page.mjs";

const source = `---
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
const english = bodyFigures(source);
const chinese = bodyFigures(source.replace("map-en", "map-zh"));

describe("social card figures", () => {
  it("reads figures and diagrams in order and skips code samples", () => {
    assert.deepEqual(english.images, ["/x/photo.webp", "/x/map-en.svg"]);
    assert.deepEqual(english.diagrams, ["flowchart LR\nA --> B"]);
  });

  it("distinguishes visible images from comments, inline examples and remote images", () => {
    const { images } = bodyFigures([
      "`![Example](/missing.png)`",
      "<!-- <img src='/old.webp'> -->",
      "![](//example.org/photo.jpg)",
      "![Figure](/plot(1).svg)",
      "<img src='/photo.webp'>",
      "",
      "![Chart][chart]",
      "",
      "[chart]: /chart.png",
    ].join("\n"));
    assert.deepEqual(images, ["/plot(1).svg", "/photo.webp", "/chart.png"]);
  });

  it("recognizes tilde fences like TCP vs UDP and skips nested examples", () => {
    const { diagrams } = bodyFigures([
      "````markdown", "```mermaid", "not a diagram", "```", "````",
      "~~~mermaid", "flowchart TD", "A ~~~ B", "~~~",
    ].join("\r\n"));
    assert.deepEqual(diagrams, ["flowchart TD\nA ~~~ B"]);
  });

  it("keeps translated figures when the versions contain different diagrams", () => {
    const original = bodyFigures("~~~mermaid\nflowchart LR\nA --> B\n~~~");
    const translated = bodyFigures("~~~mermaid\nsequenceDiagram\n甲->>乙: 你好\n~~~");
    const result = pickDiagrams(original, translated);
    assert.deepEqual(result.diagrams, translated.diagrams);
    assert.deepEqual(result.localizedDiagrams, translated.diagrams);
    assert.equal(pickCover(original, undefined, chinese)?.src, "/x/photo.webp");
  });

  it("rejects empty or out of bounds crops before rendering", () => {
    for (const crop of [[0, 0, 0, 1], [0, 0, 1, 0], [0.5, 0, 0.6, 1], [0, 0.5, 1, 0.6], [-1, 0, 1, 1]]) {
      assert.throws(() => pickCover(english, { src: "/x/photo.webp", crop }), /Invalid socialCover/);
    }
  });

  it("defaults to the first image and keeps diagrams whole", () => {
    assert.deepEqual(pickCover(english, undefined), { src: "/x/photo.webp", crop: [0, 0, 1, 1], fit: "cover" });
    assert.equal(pickCover(english, { src: "/x/map-en.svg" })?.fit, "contain");
    assert.equal(pickCover(bodyFigures("---\ntitle: A\n---\nText only"), undefined), undefined);
  });

  it("uses the translated version of the chosen figure", () => {
    const cover = { src: "/x/map-en.svg", crop: [0, 0.2, 1, 0.8] };
    assert.deepEqual(pickCover(english, cover, chinese), { src: "/x/map-zh.svg", crop: cover.crop, fit: "contain" });
    assert.equal(pickCover(english, cover, bodyFigures("No figures here"))?.src, "/x/map-en.svg");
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
          const { src } = pickCover(bodyFigures(source), data.socialCover, version && bodyFigures(version))!;
          assert.ok(existsSync(site.pathname + src), `${name}: ${src}`);
        }
      }
    }
    assert.ok(covers > 0);
  });

  it("leads Chinese engineering cards with the bundled CJK font", () => {
    // Listed after Latin system fonts, it was skipped on Linux and titles became empty boxes.
    const page = readFileSync(new URL("../scripts/lib/social-card-page.mjs", import.meta.url), "utf8");
    assert.match(page, /\.workbench\.chinese \.text \{ font-family: "Card Sans SC"/);
  });

  it("carries the bundled CJK font inside SVG covers with live Chinese text", () => {
    // Shown through <img>, the SVG cannot see the card's fonts, so its labels became empty boxes on Linux.
    const file = "../public/images/ai/ridge-regression-lasso/constraint-geometry";
    const chinese = embedCjkFont(readFileSync(new URL(`${file}-zh.svg`, import.meta.url), "utf8"), "AAAA");
    assert.match(chinese, /<svg\b[^>]*><style>@font-face \{ font-family: "Card CJK"; src: url\("data:font\/ttf;base64,AAAA"\); unicode-range: /);
    assert.match(chinese, /<g font-family="'Card CJK', system-ui, /);
    const styled = embedCjkFont(`<svg><style>text { font-family: Arial }</style><text style='font-family: "Arial"'>中</text></svg>`, "AAAA");
    assert.equal(styled.match(/font-family: Card CJK, /g)?.length, 2);
    // Figures without live Chinese text are served unchanged.
    for (const svg of [readFileSync(new URL(`${file}-en.svg`, import.meta.url), "utf8"), "<svg><title>中</title><path d='M0 0'/></svg>"]) {
      assert.equal(embedCjkFont(svg, "AAAA"), svg);
    }
  });
});
