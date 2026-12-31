import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { describe, it } from "node:test";
import { parse } from "yaml";
import { aiTopicName, orderAIArticles } from "../src/data/ai.ts";

const topic = "A Unified Framework for Machine Learning";
const chineseTopic = "机器学习的统一框架";
const retiredTopics = ["Model Evaluation and Tuning", "End-to-End Learning Pipelines"];
const retiredChineseTopics = ["模型评估与调参", "端到端学习流程"];
const directory = "../src/content/ai/";
const entries = readdirSync(new URL(directory, import.meta.url)).filter(name => name.endsWith(".md")).map(name => {
  const data = parse(readFileSync(new URL(`${directory}${name}`, import.meta.url), "utf8").split("---")[1]);
  return { id: name.replace(/\.md$/, ""), data: { ...data, date: new Date(data.date) } };
});
const entry = (id: string) => entries.find(item => item.id === id)!;

describe("AI Foundations topic assignments", () => {
  it("places both evaluation lessons under A Unified Framework for Machine Learning", () => {
    const crossValidation = entry("cross-validation-and-hyperparameter-search");
    const pipeline = entry("complete-learning-pipeline-from-scratch");
    assert.equal(aiTopicName(topic, "en"), topic);
    assert.equal(aiTopicName(topic, "zh-CN"), chineseTopic);
    for (const lesson of [crossValidation, pipeline]) {
      assert.equal(lesson.data.topic, topic, lesson.id);
      assert.equal(aiTopicName(lesson.data.topic, "zh-CN"), chineseTopic, lesson.id);
    }
    assert.equal(crossValidation.data.order, 24);
    assert.equal(pipeline.data.order, 25);
    const unified = orderAIArticles(entries.filter(item => item.data.topic === topic)).map(item => item.id);
    assert.ok(unified.indexOf("regularization-and-model-selection") < unified.indexOf(crossValidation.id));
    assert.deepEqual(unified.slice(-2), [crossValidation.id, pipeline.id]);
    assert.equal(unified.includes("linear-regression-and-ordinary-least-squares"), false);
  });

  it("removes the retired empty subcategories from metadata and topic labels", () => {
    const config = readFileSync(new URL("../src/data/ai.ts", import.meta.url), "utf8");
    for (const retired of retiredTopics) {
      assert.equal(entries.some(item => item.data.topic === retired), false, retired);
      assert.equal(aiTopicName(retired, "zh-CN"), retired, retired);
      assert.equal(config.includes(retired), false, retired);
    }
    for (const retired of retiredChineseTopics) assert.equal(config.includes(retired), false, retired);
    assert.deepEqual([...new Set(entries.map(item => item.data.topic))].sort(), [
      "A Unified Framework for Machine Learning",
      "Building Good Experimental Habits",
      "Decision Trees and Ensemble Learning",
      "From Real-World Problems to AI Tasks",
      "Introduction to AI",
      "Regression and Classification Models",
      "Unsupervised Learning and Feature Engineering",
    ]);
  });
});
