#!/usr/bin/env node

import { copyFile, mkdir, readdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repositoryDir = path.resolve(scriptDir, "..", "..");
const outputDir = path.resolve(scriptDir, "..", "dist");
const sourceDigests = path.join(repositoryDir, "digests");
const legacyDigests = path.join(outputDir, "digests");
const site = new URL(process.env.SITE_URL || "https://systemcraftlab.com");
const base = (process.env.BASE_PATH ?? "/").split("/").filter(Boolean).join("/");
const digestName = /^digest-(\d{4}-\d{2}-\d{2})\.md$/;

await copyFile(path.join(repositoryDir, "rss.xml"), path.join(outputDir, "rss.xml"));
await mkdir(legacyDigests, { recursive: true });

const files = (await readdir(sourceDigests, { withFileTypes: true }))
  .filter((file) => file.isFile() && digestName.test(file.name));
for (const { name } of files) {
  const date = name.match(digestName)[1];
  const destination = `/${base ? `${base}/` : ""}eng-digest/${date}/`;
  const canonical = new URL(destination, site);
  const redirect = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>Engineering Digest ${date}</title>
<link rel="canonical" href="${canonical}">
<meta http-equiv="refresh" content="0;url=${destination}">
<a href="${destination}">Read the Engineering Digest for ${date}</a>
</html>
`;
  await copyFile(path.join(sourceDigests, name), path.join(legacyDigests, name));
  await writeFile(path.join(legacyDigests, `digest-${date}.html`), redirect);
}

console.log(`Copied rss.xml and ${files.length} raw Digest files. Wrote ${files.length} legacy HTML redirects.`);
