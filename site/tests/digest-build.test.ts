import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { copyFile, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";

test("keeps old Digest URLs available and removes the last deleted import", async (t) => {
  const root = await mkdtemp(path.join(tmpdir(), "digest-build-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  const source = path.join(root, "digests");
  const site = path.join(root, "site");
  const scripts = path.join(site, "scripts");
  const dist = path.join(site, "dist");
  await Promise.all([source, scripts, dist].map((dir) => mkdir(dir, { recursive: true })));
  const markdown = "# Sample digest\n\nOne article.\n";
  const date = "2026-12-15";
  const basename = `digest-${date}`;
  const sourceFile = path.join(source, `${basename}.md`);
  await writeFile(sourceFile, markdown);
  await writeFile(path.join(root, "rss.xml"), "<rss></rss>");
  const env = { ...process.env, SITE_URL: "https://example.com", BASE_PATH: "/project/" };
  for (const script of ["import-digests.mjs", "copy-legacy-artifacts.mjs"]) {
    const destination = path.join(scripts, script);
    await copyFile(new URL(`../scripts/${script}`, import.meta.url), destination);
    execFileSync(process.execPath, [destination], { env });
  }

  const output = path.join(site, "src/content/generated-digests");
  const legacy = path.join(dist, "digests");
  assert.deepEqual(await readdir(output), [`${date}.md`]);
  assert.equal(await readFile(path.join(legacy, `${basename}.md`), "utf8"), markdown);
  const redirect = await readFile(path.join(legacy, `${basename}.html`), "utf8");
  assert.ok(redirect.includes(`content="0;url=/project/eng-digest/${date}/"`));
  assert.ok(redirect.includes(`href="https://example.com/project/eng-digest/${date}/"`));

  await rm(sourceFile);
  execFileSync(process.execPath, [path.join(scripts, "import-digests.mjs")], { env, stdio: "pipe" });
  assert.deepEqual(await readdir(output), []);
});
