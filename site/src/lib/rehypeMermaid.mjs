// Render ```mermaid blocks to inline SVG at build time, so article pages ship
// no Mermaid JavaScript. Mermaid needs a real DOM to measure text, so
// mermaid-isomorphic drives a headless Chromium through Playwright (the same
// browser the e2e suite installs).
//
// Each diagram is rendered twice, once per site theme, and both SVGs go into
// one .mermaid-diagram container; global.css shows the one matching the
// current theme, so the theme toggle switches diagrams without re-rendering.
//
// Shiki must skip mermaid (markdown.syntaxHighlight.excludeLangs) so the block
// reaches this plugin as a plain <pre><code class="language-mermaid">.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { fromHtml } from "hast-util-from-html";
import { toText } from "hast-util-to-text";
import { createMermaidRenderer } from "mermaid-isomorphic";
import { visit } from "unist-util-visit";
import {
  createDiagramCache,
  defaultMermaidCacheDir,
  defaultMermaidFontFamily,
  diagramCacheKey,
  mermaidRuntimeVersions,
  pageKeyForFile,
  pagePrefix,
  readDiagramCache,
  rewritePrefix,
  stablePrefix,
  writeDiagramCache,
} from "./mermaidCache.mjs";

const fontFamily = defaultMermaidFontFamily;

const themes = [
  { name: "light", mermaidTheme: "default" },
  { name: "dark", mermaidTheme: "dark" },
];

// Mermaid's default max-width shrinks large diagrams until labels are
// unreadable. Keep a useful scale and let the container scroll instead.
const maxDiagramWidth = 1800;
const diagramScale = 0.75;
const cjkDiagramFont = "Build Noto Sans SC";
let cjkDiagramFontStyles;

function diagramFontStyles() {
  if (!cjkDiagramFontStyles) {
    const font = readFileSync(new URL("../../scripts/fonts/NotoSansSC-Regular.ttf", import.meta.url));
    // The render page uses a file URL. Data URLs let Chromium load this font
    // without allowing cross-file font requests or changing browser flags.
    const css = `@font-face {
      font-family: "${cjkDiagramFont}";
      src: url(data:font/ttf;base64,${font.toString("base64")}) format("truetype");
      unicode-range: U+3000-303F, U+3400-9FFF, U+FF00-FFEF;
    }`;
    cjkDiagramFontStyles = `data:text/css;base64,${Buffer.from(css).toString("base64")}`;
  }
  return cjkDiagramFontStyles;
}

let renderer;
const siteRoot = fileURLToPath(new URL("../../", import.meta.url));
const cacheDir = defaultMermaidCacheDir;
const { mermaidVersion, playwrightVersion, platform } = mermaidRuntimeVersions();
const diagramCache = createDiagramCache({
  readCache: (key) => readDiagramCache(cacheDir, key),
  writeCache: (key, value) => writeDiagramCache(cacheDir, key, value),
});

function isMermaidBlock(node) {
  if (node.type !== "element" || node.tagName !== "pre") return false;
  const code = node.children.find((child) => child.type === "element");
  return code?.tagName === "code" &&
    (code.properties.className ?? []).includes("language-mermaid");
}

function toSvgNode(svg, theme, fallbackWidth, intrinsicDimensions) {
  const node = fromHtml(svg, { fragment: true }).children.find(
    (child) => child.type === "element" && child.tagName === "svg"
  );
  if (!node) throw new Error("Mermaid output contained no <svg> element");
  // HTML labels live in <foreignObject>, but the serializer stays in SVG mode
  // there and writes <br> as <br></br>; browsers read the stray </br> as a
  // second break, which pushes the label's last line out of its box. An
  // empty block-level span breaks the line the same way and survives.
  visit(node, "element", (child) => {
    if (child.tagName !== "br") return;
    child.tagName = "span";
    child.properties = { style: "display: block;" };
  });
  const viewBox = String(node.properties.viewBox ?? "").trim().split(/\s+/).map(Number);
  const viewBoxWidth = viewBox[2];
  const viewBoxHeight = viewBox[3];
  const naturalWidth = viewBoxWidth || fallbackWidth;
  const width = Math.min(maxDiagramWidth, Math.ceil(naturalWidth * diagramScale));
  node.properties.className = [...(node.properties.className ?? []), `mermaid-${theme}`];
  node.properties.style = `max-width: none; width: max(100%, ${width}px); height: auto;`;
  if (intrinsicDimensions && viewBoxWidth > 0 && viewBoxHeight > 0) {
    // Explicit intrinsic dimensions reserve the SVG's height before labels or
    // styles finish loading. CSS still controls its responsive display width.
    node.properties.width = viewBoxWidth;
    node.properties.height = viewBoxHeight;
  }
  return node;
}

export default function rehypeMermaid({ intrinsicDimensions = true } = {}) {
  return async (tree, file) => {
    const blocks = [];
    visit(tree, "element", (node, index, parent) => {
      if (!isMermaidBlock(node) || !parent || index === undefined) return;
      blocks.push({ node, parent, source: toText(node, { whitespace: "pre" }).trim() });
    });
    if (blocks.length === 0) return;

    renderer ??= createMermaidRenderer();
    const sources = blocks.map((block) => block.source);
    // SVG ids must be unique per page, and Mermaid scopes each diagram's
    // inline <style> by id, so a reused id would restyle another diagram.
    // Include the source file path so bilingual articles that share an
    // untranslated diagram never collide when both panes live in one HTML doc.
    const fileIdentity = file.path ? path.relative(siteRoot, file.path).split(path.sep).join("/") : "";
    const pageKey = pageKeyForFile(fileIdentity, sources);
    let rendered;
    try {
      rendered = await Promise.all(themes.map(({ name, mermaidTheme }) => diagramCache.render({
        sources,
        themeName: name,
        mermaidTheme,
        fontFamily,
        mermaidVersion,
        playwrightVersion,
        platform,
        renderBatch: (batch, prefix) => renderer(batch, {
          prefix,
          // Load the same measurement font on every build host for diagrams
          // that opt in, independent of the host's system font discovery.
          css: batch.some((source) => source.includes(cjkDiagramFont)) ? diagramFontStyles() : undefined,
          mermaidConfig: { theme: mermaidTheme, fontFamily },
        }),
      })));
    } catch (error) {
      throw new Error(
        `${file.path ?? "markdown"}: Mermaid diagram (${error.themeName ?? "unknown"} theme) failed to render: ${error.message}`,
        { cause: error },
      );
    }

    blocks.forEach((block, i) => {
      const svgs = themes.map(({ name, mermaidTheme }, t) => {
        const value = rendered[t][i];
        const key = diagramCacheKey({
          source: block.source,
          themeName: name,
          mermaidTheme,
          fontFamily,
          mermaidVersion,
          playwrightVersion,
          platform,
        });
        return toSvgNode(
          rewritePrefix(value.svg, stablePrefix(key), pagePrefix(pageKey, i, name)),
          name,
          value.width,
          intrinsicDimensions,
        );
      });
      const container = {
        type: "element",
        tagName: "div",
        properties: {
          className: ["mermaid-diagram"],
          tabIndex: 0,
          role: "group",
          ariaLabel: "Architecture diagram, scroll horizontally to explore",
        },
        children: svgs,
      };
      block.parent.children.splice(block.parent.children.indexOf(block.node), 1, container);
    });
  };
}
