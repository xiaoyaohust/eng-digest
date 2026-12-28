import type { ArticleLanguage } from "../lib/articleLanguages.ts";

/** Chinese names of the topics that group Engineering Field Notes. */
const chineseTopics: Readonly<Record<string, string>> = {
  "System Design Fundamentals": "系统设计基础",
  "Computer Networking Fundamentals": "计算机网络基础",
  "What Happens During a Web Request": "一个 Web 请求究竟经历了什么",
};

export function fieldNoteTopicName(topic: string, lang: ArticleLanguage): string {
  return lang === "zh-CN" ? chineseTopics[topic] ?? topic : topic;
}

/** Anchor on the index. It excludes the topic's position, which changes as articles are added. */
export function fieldNoteTopicId(topic: string): string {
  return `field-topic-${topic.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "")}`;
}
