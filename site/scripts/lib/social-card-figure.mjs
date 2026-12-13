// Picks the figure an article's share card shows. Pure functions only: the
// card generator does the rendering, and tests/social-card-figure.test.ts
// covers these rules.

/** Article body without frontmatter. */
const bodyOf = (source) => source.replace(/^---\s*\n[\s\S]*?\n---\s*(\n|$)/, "");

/** Local image paths in reading order, ignoring examples inside code fences. */
export function bodyImages(source) {
  const body = bodyOf(source).replace(/^(`{3,}|~{3,})[^\n]*\n[\s\S]*?^\1[ \t]*$/gm, "");
  return [...body.matchAll(/<img\b[^>]*?\ssrc="([^"]+)"|!\[[^\]]*\]\(([^)\s]+)[^)]*\)/g)]
    .map((match) => match[1] ?? match[2])
    .filter((src) => src.startsWith("/"));
}

/** Mermaid sources in reading order. */
export function bodyDiagrams(source) {
  return [...bodyOf(source).matchAll(/^```mermaid[^\n]*\n([\s\S]*?)^```[ \t]*$/gm)].map((match) => match[1].trim());
}

/**
 * The image for a card, as { src, crop, fit }, or undefined if the article has
 * no image files. `translated` is the translation's source: its figures sit in
 * the same order as the original's, so the card gets the localized version.
 */
export function pickCover(source, cover, translated) {
  const originals = bodyImages(source);
  const index = cover ? originals.indexOf(cover.src) : 0;
  if (index < 0) {
    throw new Error(`socialCover.src must be an image used in the article body: ${cover.src}`);
  }
  if (originals.length === 0) return undefined;
  const localized = translated === undefined ? undefined : bodyImages(translated);
  // Never guess when the two versions do not carry the same set of figures.
  const src = localized?.length === originals.length ? localized[index] : originals[index];
  return {
    src,
    crop: cover?.crop ?? [0, 0, 1, 1],
    // Diagrams lose their meaning when trimmed; photographs fill the frame.
    fit: cover?.fit ?? (/\.(svg|png)$/i.test(src) ? "contain" : "cover"),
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

/** Index of the diagram whose text comes out largest in the frame. */
export function mostLegible(sizes, frame) {
  // Beyond this scale everything is easy to read, so the earlier one wins.
  const scale = ({ width, height }) => Math.min(frame.width / width, frame.height / height, 1.4);
  return sizes.reduce((best, size, index) => scale(size) > scale(sizes[best]) ? index : best, 0);
}
