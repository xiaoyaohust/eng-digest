import { getCollection, type CollectionEntry } from "astro:content";
import { scienceArticleHref, SCIENCE_SECTION_NAME } from "../data/scienceProjects";
import { aiArticleHref, AI_SECTION_NAME } from "../data/ai";
import { personalArticleHref, PERSONAL_SECTION_NAME } from "../data/personal";
import { newestFirst } from "./contentOrdering";

/** Digests per page of the daily archive.
 *
 * Page 1 is rendered by pages/eng-digest/index.astro and pages 2..n by
 * pages/eng-digest/page/[page].astro. Both slice the same sorted list, so if
 * they disagree the archive silently repeats or skips whole days at the
 * boundary — hence one constant rather than a literal in each file. */
export const DIGEST_PAGE_SIZE = 24;

/** Non-draft entries, newest first. Draft filtering happens once, here,
 * so no page template has to remember to do it itself. */
export async function published<C extends "system-design" | "coding" | "interviews" | "field-notes" | "science" | "ai" | "personal">(
  collection: C
): Promise<CollectionEntry<C>[]> {
  const entries = await getCollection(collection, ({ data }) => !data.draft);
  return newestFirst(entries);
}

export async function publishedDigests() {
  const entries = await getCollection("generated-digests");
  return newestFirst(entries);
}

export async function publishedWeeklyDigests() {
  const entries = await getCollection("generated-weekly");
  return entries.sort((a, b) => b.data.weekStart.valueOf() - a.data.weekStart.valueOf());
}

interface RelatedCandidate {
  slug: string;
  href: string;
  title: string;
  kicker: string;
  tags: string[];
}

let cachedCandidatesPromise: Promise<RelatedCandidate[]> | undefined;

async function computeAllCandidates(): Promise<RelatedCandidate[]> {
  const [systemDesign, coding, interviews, fieldNotes, science, ai, personal] = await Promise.all([
    published("system-design"),
    published("coding"),
    published("interviews"),
    published("field-notes"),
    published("science"),
    published("ai"),
    published("personal"),
  ]);

  return [
    ...ai.map((e) => ({
      slug: e.id,
      href: aiArticleHref(e),
      title: e.data.title,
      kicker: AI_SECTION_NAME,
      tags: e.data.tags,
    })),
    ...science.map((e) => ({
      slug: e.id,
      href: scienceArticleHref(e),
      title: e.data.title,
      kicker: SCIENCE_SECTION_NAME,
      tags: e.data.tags,
    })),
    ...systemDesign.map((e) => ({
      slug: e.id,
      href: `/system-design/${e.id}/`,
      title: e.data.title,
      kicker: "System Design",
      tags: e.data.tags,
    })),
    ...coding.map((e) => ({
      slug: e.id,
      href: `/coding/${e.id}/`,
      title: e.data.title,
      kicker: "Coding",
      tags: e.data.tags,
    })),
    ...interviews.map((e) => ({
      slug: e.id,
      href: `/interviews/${e.id}/`,
      title: e.data.title,
      kicker: "Interview",
      tags: e.data.tags,
    })),
    ...fieldNotes.map((e) => ({
      slug: e.id,
      href: `/field-notes/${e.id}/`,
      title: e.data.title,
      kicker: "Engineering Field Notes",
      tags: e.data.tags,
    })),
    ...personal.map((e) => ({
      slug: e.id,
      href: personalArticleHref(e),
      title: e.data.title,
      kicker: PERSONAL_SECTION_NAME,
      tags: e.data.tags,
    })),
  ];
}

/** Flattened, cross-collection candidate list for "Related" lookups.
 * Memoized during static builds so every article page does not rescan all 7 collections. */
export async function allCandidates(): Promise<RelatedCandidate[]> {
  if (import.meta.env.DEV) return computeAllCandidates();
  cachedCandidatesPromise ??= computeAllCandidates();
  return cachedCandidatesPromise;
}

/** Up to `limit` entries (any section) sharing the most tags with `tags`. */
export function findRelated(
  tags: string[],
  candidates: RelatedCandidate[],
  currentHref: string,
  limit = 3
) {
  const tagSet = new Set(tags);
  return candidates
    .filter((c) => c.href !== currentHref)
    .map((c) => ({
      ...c,
      overlap: c.tags.filter((t) => tagSet.has(t)).length,
    }))
    .filter((c) => c.overlap > 0)
    .sort((a, b) => b.overlap - a.overlap)
    .slice(0, limit);
}
