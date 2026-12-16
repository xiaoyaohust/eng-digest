// Pagefind UI loads this adapter via bundlePath. Each language's index
// is loaded only when a query first uses it.
const hanWords = /\p{Script=Han}+/gu;
const hasHan = /\p{Script=Han}/u;
const segmenter = typeof Intl.Segmenter === "function"
  ? new Intl.Segmenter("zh-CN", { granularity: "word" })
  : undefined;
const engines = new Map();
let searchOptions;

export function options(value) {
  searchOptions = value;
}

// This site indexes article text and has no Pagefind filters.
export function filters() {
  return {};
}

function engineFor(term) {
  const language = hasHan.test(term) ? "zh" : "en";
  if (!engines.has(language)) {
    const folder = language === "zh" ? "pagefind-zh" : "pagefind";
    const entry = new URL(`../${folder}/pagefind.js`, import.meta.url);
    engines.set(language, import(entry.href).then(async (engine) => {
      if (searchOptions) await engine.options(searchOptions);
      return engine;
    }));
  }
  return engines.get(language);
}

function searchTerm(term) {
  // The search page itself is English. Give the Chinese index word boundaries
  // even when Pagefind detects English as the page language.
  if (!segmenter) return term;
  return term.replace(hanWords, (text) => {
    const words = Array.from(segmenter.segment(text), ({ segment }) => segment);
    return ` ${words.join(" ")} `;
  }).trim();
}

export async function search(term, opts) {
  const engine = await engineFor(term);
  return engine.search(searchTerm(term), opts);
}

export async function preload(term, opts) {
  const engine = await engineFor(term);
  return engine.preload(searchTerm(term), opts);
}
