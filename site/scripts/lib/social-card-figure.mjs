// Picks the figure an article's share card shows. Pure functions only: the
// card generator does the rendering, and tests/social-card-figure.test.ts
// covers these rules.

import { fromHtml } from "hast-util-from-html";
import { fromMarkdown } from "mdast-util-from-markdown";
import { visit } from "unist-util-visit";
import { socialCoverSchema } from "../../src/lib/socialCover.ts";

/** Parse the body once, so examples in code and comments never become figures. */
export function bodyFigures(source) {
  const tree = fromMarkdown(source.replace(/^---\s*\n[\s\S]*?\n---\s*(\n|$)/, ""));
  const images = [];
  const diagrams = [];
  const references = new Map();
  visit(tree, "definition", ({ identifier, url }) => {
    if (!references.has(identifier)) references.set(identifier, url);
  });
  const addImage = (src) => {
    if (src?.startsWith("/") && !src.startsWith("//")) images.push(src);
  };
  visit(tree, (node) => {
    if (node.type === "image") addImage(node.url);
    if (node.type === "imageReference") addImage(references.get(node.identifier));
    if (node.type === "html" && /<img\b/i.test(node.value)) {
      visit(fromHtml(node.value, { fragment: true }), "element", (element) => {
        if (element.tagName === "img") addImage(element.properties.src);
      });
    }
    if (node.type === "code" && node.lang === "mermaid") diagrams.push(node.value.trim().replace(/\r\n?/g, "\n"));
  });
  return { images, diagrams };
}

/**
 * The image for a card, as { src, crop, fit }, or undefined if the article has
 * no image files. A translation normally has the same figures in the same order.
 */
export function pickCover({ images: originals }, cover, translated) {
  if (cover !== undefined) {
    const result = socialCoverSchema.safeParse(cover);
    if (!result.success) throw new Error(`Invalid socialCover for ${cover?.src}: ${result.error.message}`);
  }
  const index = cover ? originals.indexOf(cover.src) : 0;
  if (index < 0) {
    throw new Error(`socialCover.src must be an image used in the article body: ${cover.src}`);
  }
  // Only transfer an explicit crop when the figures line up.
  const localized = translated?.images;
  const useLocalized = localized?.length === originals.length || !cover;
  const src = (useLocalized && localized?.[index]) || originals[index];
  if (!src) return undefined;
  return {
    src,
    crop: cover?.crop ?? [0, 0, 1, 1],
    // Diagrams lose their meaning when trimmed; photographs fill the frame.
    fit: cover?.fit ?? (/\.(svg|png)(?:[?#]|$)/i.test(src) ? "contain" : "cover"),
  };
}

/**
 * The diagram as written plus, for flowcharts, the same one laid out the other
 * way. A long left-to-right chain shrinks to a thread on a card but reads
 * well from top to bottom.
 */
export function diagramLayouts(source) {
  const header = /^(\s*(?:flowchart|graph)\s+)(LR|RL|TB|TD|BT)\b/m;
  const direction = source.match(header)?.[2];
  if (!direction) return [source];
  return [source, source.replace(header, `$1${/[LR]{2}/.test(direction) ? "TB" : "LR"}`)];
}

/** Share the winning layout only when each diagram has a matching set of layouts. */
export function pickDiagrams(original, translated = original) {
  const layouts = original.diagrams.map(diagramLayouts);
  const local = translated.diagrams.map(diagramLayouts);
  const aligned = layouts.length === local.length && layouts.every((group, i) => group.length === local[i].length);
  const diagrams = (aligned || !local.length ? layouts : local).flat();
  return { diagrams, localizedDiagrams: local.length ? local.flat() : diagrams };
}

/** Index of the diagram whose text comes out largest in the frame. */
export function mostLegible(sizes, frame) {
  // Beyond this scale everything is easy to read, so the earlier one wins.
  const scale = ({ width, height }) => Math.min(frame.width / width, frame.height / height, 1.4);
  return sizes.reduce((best, size, index) => scale(size) > scale(sizes[best]) ? index : best, 0);
}
