export const PERSONAL_SECTION_NAME = "Personal Interest";
export const PERSONAL_SECTION_DESCRIPTION =
  "History, languages, and travel: reading notes and essays from outside engineering work.";

// Add a category here, then use its ID as `category` in article frontmatter.
// Display order on the section page follows this list.
export const personalCategoryIds = ["china-history", "history-talks", "spanish", "travel"] as const;
export type PersonalCategoryId = (typeof personalCategoryIds)[number];

/** The imperial Siku Quanshu bound its four divisions in four cover colors. */
export type BookColor = "red" | "blue" | "green" | "brown";
/** 閒情, "leisurely pursuits", after Li Yu's 閒情偶寄. */
export const PERSONAL_SECTION_SEAL = "閒情";

export const personalCategories: Record<PersonalCategoryId, {
  name: string;
  /** Column name on Chinese share cards; the site's listings stay in English. */
  chineseName: string;
  subtitle: string;
  description: string;
  /** Cover color and seal character of the column's book. */
  color: BookColor;
  seal: string;
}> = {
  "china-history": {
    name: "A General History of China",
    chineseName: "中国通史",
    subtitle: "Evidence, people, and historical change",
    description: "Chinese history through focused essays on archaeological evidence, people, institutions, and social change.",
    color: "red",
    seal: "史",
  },
  "history-talks": {
    name: "History Talks",
    chineseName: "历史漫谈",
    subtitle: "Essays on the past",
    description: "Essays on people, events, and turning points from world history.",
    color: "blue",
    seal: "談",
  },
  spanish: {
    name: "Spanish Learning",
    chineseName: "西班牙语学习",
    subtitle: "Aprendiendo español",
    description: "Spanish from Zero to Advanced, a textbook for Chinese speakers published section by section, with grammar, vocabulary, and practice.",
    color: "green",
    seal: "語",
  },
  travel: {
    name: "Travel Blog",
    chineseName: "旅行札记",
    subtitle: "Places and journeys",
    description: "Trip notes, routes, and impressions from places visited.",
    color: "brown",
    seal: "遊",
  },
};

export function personalArticleHref(entry: { id: string; data: { category: PersonalCategoryId } }): string {
  return `/personal/${entry.data.category}/${entry.id}/`;
}

/** Keep manually named chapter anchors stable when newer articles are added. */
export function personalTopicId(topic: string): string {
  // Preserve the chapter anchor published before its display name became English.
  const originalName = topic === "Chapter 1: The Natural Environment and Archaeological Evidence of Prehistoric China"
    ? "第一章 史前中国的自然环境与考古学证据" : topic;
  return `personal-topic-${encodeURIComponent(originalName)}`;
}
