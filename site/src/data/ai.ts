import type { ArticleLanguage } from "../lib/articleLanguages.ts";

export const AI_SECTION_NAME = "AI Foundations";
export const AI_SECTION_DESCRIPTION =
  "Learn artificial intelligence through clear explanations, small experiments, and exercises, from first principles to models and agents.";

const chineseTopics: Readonly<Record<string, string>> = {
  "Introduction to AI": "人工智能导论",
  "From Real-World Problems to AI Tasks": "从现实问题到 AI 任务",
  "Building Good Experimental Habits": "建立正确的实验习惯",
  "A Unified Framework for Machine Learning": "机器学习的统一框架",
  "Regression and Classification Models": "回归与分类模型",
  "Decision Trees and Ensemble Learning": "决策树与集成学习",
  "Unsupervised Learning and Feature Engineering": "无监督学习与特征工程",
};

export function aiSectionName(lang: ArticleLanguage): string {
  return lang === "zh-CN" ? "人工智能基础" : AI_SECTION_NAME;
}

export function aiIndexHref(lang: ArticleLanguage): string {
  return lang === "zh-CN" ? "/zh/ai/" : "/ai/";
}

export function aiTopicName(topic: string, lang: ArticleLanguage): string {
  return lang === "zh-CN" ? chineseTopics[topic] ?? topic : topic;
}

export function aiArticleHref(entry: { id: string }): string {
  return `/ai/${entry.id}/`;
}

/** Encoding the full name keeps topic anchors stable when publication order changes. */
export function aiTopicId(topic: string): string {
  return `ai-topic-${encodeURIComponent(topic)}`;
}

/** Reading order is editorial, independent of the date an article was added. */
export function orderAIArticles<T extends { data: { order: number; date: Date }; id: string }>(entries: T[]): T[] {
  return [...entries].sort((a, b) => a.data.order - b.data.order || a.id.localeCompare(b.id));
}
