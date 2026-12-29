interface DatedEntry {
  id: string;
  data: { date: Date };
}

/** Publication date controls freshness; editing an old article does not move it.
 * Same-date entries use a stable ID tie-breaker rather than filesystem order. */
export function newestFirst<T extends DatedEntry>(entries: readonly T[]): T[] {
  return [...entries].sort((a, b) =>
    b.data.date.valueOf() - a.data.date.valueOf() || a.id.localeCompare(b.id));
}

/** Newest article determines each group's position. Input order is irrelevant;
 * group names break same-date ties, and articles within each group are newest first. */
export function groupByLatestArticle<T extends DatedEntry, K extends string>(
  entries: readonly T[],
  groupKey: (entry: T) => K,
): [K, T[]][] {
  const groups = new Map<K, T[]>();
  for (const entry of newestFirst(entries)) {
    const key = groupKey(entry);
    const group = groups.get(key);
    if (group) group.push(entry);
    else groups.set(key, [entry]);
  }
  return [...groups].sort(([keyA, a], [keyB, b]) =>
    b[0].data.date.valueOf() - a[0].data.date.valueOf() || keyA.localeCompare(keyB));
}

/** Textbook sections numbered in their titles ("1.2 ...") are listed in book
 * order. A group with any unnumbered title keeps the order it came in. */
export function inReadingOrder<T extends { data: { title: string } }>(entries: readonly T[]): T[] {
  const numbered = entries.map((entry) => ({ entry, number: entry.data.title.match(/^(\d+)\.(\d+) /) }));
  if (numbered.some(({ number }) => !number)) return [...entries];
  return numbered
    .sort((a, b) => Number(a.number![1]) - Number(b.number![1]) || Number(a.number![2]) - Number(b.number![2]))
    .map(({ entry }) => entry);
}

/** Chapters of a numbered textbook are listed in book order. A column with any
 * unnumbered title keeps the order its groups came in. */
export function chaptersInReadingOrder<K, T extends { data: { title: string } }>(groups: readonly [K, T[]][]): [K, T[]][] {
  const chapter = ({ data }: T) => Number(data.title.match(/^(\d+)\.\d+ /)?.[1] ?? NaN);
  if (groups.some(([, articles]) => articles.some((entry) => Number.isNaN(chapter(entry))))) return [...groups];
  return [...groups].sort(([, a], [, b]) => chapter(a[0]) - chapter(b[0]));
}

/** Sections of these chapters use unnumbered titles and are published in book order. */
const chaptersPublishedInOrder = new Set([
  "Chapter 5: The Origins of Neolithic Agriculture in China",
  "Chapter 6: Regional Cultures of the Early and Middle Neolithic",
]);

export function personalTopicReadingOrder<T extends DatedEntry & { data: { title: string } }>(
  category: string, topic: string, articles: readonly T[],
): T[] {
  return category === "china-history" && chaptersPublishedInOrder.has(topic)
    ? newestFirst(articles).reverse()
    : inReadingOrder(articles);
}
