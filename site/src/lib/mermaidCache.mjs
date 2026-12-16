// Chromium diagram renders are reused across pages and builds. Mermaid bakes
// the render prefix into SVG ids and scoped styles, so a cached SVG is stored
// under a source prefix and rewritten to a page-local prefix at insertion.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const mermaidCacheVersion = "2";
// Arial and Liberation Sans share metrics, so labels measured in CI's Linux
// Chromium (which ships Liberation) fit the boxes drawn around them when the
// diagram is viewed on macOS or Windows (which ship Arial).
export const defaultMermaidFontFamily = 'arial, "Liberation Sans", sans-serif';
export const defaultMermaidCacheDir = fileURLToPath(new URL("../../.cache/mermaid/", import.meta.url));

let cachedRuntimeVersions;
export function mermaidRuntimeVersions() {
  if (!cachedRuntimeVersions) {
    const readVersion = (pkg) =>
      JSON.parse(readFileSync(new URL(`../../node_modules/${pkg}/package.json`, import.meta.url), "utf8")).version;
    cachedRuntimeVersions = {
      mermaidVersion: readVersion("mermaid"),
      playwrightVersion: readVersion("playwright"),
      platform: process.platform,
    };
  }
  return cachedRuntimeVersions;
}

function viewBoxHeight(svg) {
  const match = svg.match(/\bviewBox="([^"]+)"/i);
  if (!match) return undefined;
  const height = Number(match[1].trim().split(/\s+/)[3]);
  return Number.isFinite(height) && height > 0 ? height : undefined;
}

export function diagramCacheKey({
  source,
  themeName,
  mermaidTheme,
  fontFamily,
  mermaidVersion,
  playwrightVersion = "",
  platform = "",
}) {
  return createHash("sha256")
    .update(JSON.stringify([
      mermaidCacheVersion,
      mermaidVersion,
      playwrightVersion,
      platform,
      fontFamily,
      themeName,
      mermaidTheme,
      source,
    ]))
    .digest("hex");
}

export function stablePrefix(cacheKey) {
  return `mmdc${cacheKey.slice(0, 16)}`;
}

export function pagePrefix(pageKey, index, themeName) {
  return `mmdp${pageKey}i${index}${themeName}`;
}

export function pageKeyForFile(fileIdentity, sources) {
  return createHash("sha1").update([fileIdentity ?? "", ...sources].join("\0")).digest("hex").slice(0, 8);
}

export function rewritePrefix(svg, from, to) {
  if (from === to) return svg;
  if (!svg.includes(from)) throw new Error(`Mermaid SVG is missing id prefix ${from}`);
  return svg.replaceAll(from, to);
}

function batchPrefix(sources) {
  let prefix;
  do {
    prefix = `tmp${createHash("sha256").update(`${Date.now()}-${Math.random()}`).digest("hex").slice(0, 12)}`;
  } while (sources.some((source) => source.includes(prefix)));
  return prefix;
}

export function createDiagramCache({ readCache, writeCache }) {
  const memory = new Map();
  const pending = new Map();

  function claim(key) {
    if (memory.has(key)) return { kind: "ready", value: memory.get(key) };
    const existing = pending.get(key);
    if (existing) return { kind: "wait", promise: existing.promise };
    let resolve;
    let reject;
    const promise = new Promise((res, rej) => {
      resolve = res;
      reject = rej;
    });
    // The owner can fail before it or another caller reaches the final await.
    // Observe that rejection immediately and keep the original promise for callers.
    void promise.catch(() => {});
    pending.set(key, { promise, resolve, reject });
    return { kind: "own", promise };
  }

  function settle(key, value) {
    memory.set(key, value);
    pending.get(key)?.resolve(value);
    pending.delete(key);
  }

  function fail(key, error) {
    pending.get(key)?.reject(error);
    pending.delete(key);
  }

  return {
    async render({
      sources,
      themeName,
      mermaidTheme,
      fontFamily,
      mermaidVersion,
      playwrightVersion = "",
      platform = "",
      renderBatch,
    }) {
      const slots = sources.map((source) => {
        const key = diagramCacheKey({
          source,
          themeName,
          mermaidTheme,
          fontFamily,
          mermaidVersion,
          playwrightVersion,
          platform,
        });
        return { source, key, claim: claim(key) };
      });
      const owned = slots.filter((slot) => slot.claim.kind === "own");
      const missing = [];
      try {
        const hits = await Promise.all(owned.map((slot) => readCache(slot.key)));
        for (const [index, slot] of owned.entries()) {
          const hit = hits[index];
          if (hit?.svg && Number.isFinite(hit.width) && hit.svg.includes(stablePrefix(slot.key))) {
            settle(slot.key, {
              svg: hit.svg,
              width: hit.width,
              ...(Number.isFinite(hit.height) ? { height: hit.height } : {}),
            });
          } else missing.push(slot);
        }
        if (missing.length > 0) {
          const prefix = batchPrefix(missing.map((slot) => slot.source));
          const rendered = await renderBatch(missing.map((slot) => slot.source), prefix);
          for (let index = 0; index < missing.length; index += 1) {
            const result = rendered[index];
            const slot = missing[index];
            if (!result || result.status === "rejected") {
              const error = new Error(`${result?.reason ?? "render failed"}\n${slot.source.slice(0, 180)}`);
              error.themeName = themeName;
              throw error;
            }
            const rewrittenSvg = rewritePrefix(result.value.svg, `${prefix}-${index}`, stablePrefix(slot.key));
            const height = Number.isFinite(result.value.height) ? result.value.height : viewBoxHeight(rewrittenSvg);
            const value = {
              svg: rewrittenSvg,
              width: result.value.width,
              ...(Number.isFinite(height) ? { height } : {}),
            };
            await writeCache(slot.key, value);
            settle(slot.key, value);
          }
        }
      } catch (error) {
        for (const slot of owned) fail(slot.key, error);
        throw error;
      }
      return Promise.all(slots.map((slot) => (
        slot.claim.kind === "ready" ? slot.claim.value : slot.claim.promise
      )));
    },
  };
}

export async function readDiagramCache(cacheDir, key) {
  try {
    const parsed = JSON.parse(await readFile(path.join(cacheDir, `${key}.json`), "utf8"));
    if (typeof parsed?.svg !== "string" || !Number.isFinite(parsed.width)) return undefined;
    if (!parsed.svg.includes(stablePrefix(key))) return undefined;
    const height = Number.isFinite(parsed.height) ? parsed.height : viewBoxHeight(parsed.svg);
    return { svg: parsed.svg, width: parsed.width, ...(Number.isFinite(height) ? { height } : {}) };
  } catch (error) {
    if (error.code === "ENOENT" || error instanceof SyntaxError) return undefined;
    throw error;
  }
}

export async function writeDiagramCache(cacheDir, key, value) {
  await mkdir(cacheDir, { recursive: true });
  const file = path.join(cacheDir, `${key}.json`);
  const temporary = `${file}.${process.pid}.tmp`;
  await writeFile(temporary, JSON.stringify(value));
  await rename(temporary, file);
}
