#!/usr/bin/env node

import { copyFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repositoryDir = path.resolve(scriptDir, "..", "..");
const outputDir = path.resolve(scriptDir, "..", "dist");

await copyFile(path.join(repositoryDir, "rss.xml"), path.join(outputDir, "rss.xml"));

console.log("Copied rss.xml into dist");
