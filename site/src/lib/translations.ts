import { getCollection, render, type CollectionEntry } from "astro:content";
import type { MarkdownHeading } from "astro";
import { readingTime } from "./url";

export type ArticleLang = "en" | "zh-CN";

export interface ArticleTranslation {
  key: string;
  lang: ArticleLang;
  title: string;
  description: string;
  socialImage?: CollectionEntry<"translations">["data"]["socialImage"];
  headings: MarkdownHeading[];
  readingMinutes: number;
  hasMath: boolean;
  Content: Awaited<ReturnType<typeof render>>["Content"];
}

/** Key of the translation file for an article: `<section>/<article id>`,
 * matching src/content/translations/<section>/<article id>.md. */
export function translationKey(section: string, id: string): string {
  return `${section}/${id}`;
}

let publishedTranslationsPromise: Promise<Map<string, CollectionEntry<"translations">>> | undefined;

async function loadPublishedTranslations(): Promise<Map<string, CollectionEntry<"translations">>> {
  const entries = await getCollection("translations", (entry) => !entry.data.draft);
  return new Map(entries.map((entry) => [entry.id, entry]));
}

async function publishedTranslations(): Promise<Map<string, CollectionEntry<"translations">>> {
  if (import.meta.env.DEV) return loadPublishedTranslations();
  publishedTranslationsPromise ??= loadPublishedTranslations();
  return publishedTranslationsPromise;
}

/** Preview cards display English. Pin it on entry when an article has a Chinese version. */
export async function articlePreviewHref(path: string): Promise<string> {
  const segments = path.split("/").filter(Boolean);
  // Personal and science URLs include a category or project; their translation keys do not.
  const key = translationKey(segments[0], segments[segments.length - 1]);
  const entry = (await publishedTranslations()).get(key);
  return entry?.data.lang === "zh-CN" ? `${path}?lang=en` : path;
}

/**
 * The published second-language version of an article, if one exists.
 * A translation in the article's own language is ignored, so a mislabeled
 * file never produces a toggle between two copies of the same language.
 */
export async function loadTranslation(
  section: string,
  id: string,
  primaryLang: ArticleLang = "en",
): Promise<ArticleTranslation | undefined> {
  const key = translationKey(section, id);
  const entry = (await publishedTranslations()).get(key);
  if (!entry || entry.data.lang === primaryLang) return undefined;
  const { Content, headings, remarkPluginFrontmatter } = await render(entry);
  return {
    key,
    lang: entry.data.lang,
    title: entry.data.title,
    description: entry.data.description,
    socialImage: entry.data.socialImage,
    headings,
    readingMinutes: readingTime(entry.body ?? ""),
    hasMath: remarkPluginFrontmatter.hasMath === true,
    Content,
  };
}
