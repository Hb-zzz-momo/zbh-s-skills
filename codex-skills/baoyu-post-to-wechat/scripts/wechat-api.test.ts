import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

test("API dry run checks explicit local files and URLs without uploading", (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wechat-cover-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const article = path.join(dir, "article");
  fs.mkdirSync(article);
  const html = path.join(article, "preview.html");
  fs.writeFileSync(html, "<title>Preview</title><p>Body</p>");
  fs.writeFileSync(path.join(article, "preview.md"), "---\r\ncover_image: a b.png\r\n---\r\n");
  fs.writeFileSync(path.join(article, "a b.png"), "fixture");
  fs.writeFileSync(path.join(dir, "override.jpg"), "fixture");
  const script = fileURLToPath(new URL("./wechat-api.ts", import.meta.url));
  const run = (...args: string[]) => spawnSync(process.execPath, [script, html, "--dry-run", ...args], {
    cwd: dir, encoding: "utf8", timeout: 10000,
    env: { HOME: dir, USERPROFILE: dir, TEMP: dir, TMP: dir, SystemRoot: process.env.SystemRoot },
  });
  for (const [args, expected] of [[[], "article/a b.png"], [["--cover", "override.jpg"], "override.jpg"]] as const) {
    const result = run(...args);
    assert.equal(result.status, 0, result.stderr);
    assert.equal(JSON.parse(result.stdout).coverPath, path.join(dir, expected));
  }
  const remote = run("--cover", "https://example.invalid/cover.jpg?private=1");
  assert.equal(remote.status, 0, remote.stderr);
  assert.equal(JSON.parse(remote.stdout).coverPath, "https://example.invalid");
  assert.doesNotMatch(remote.stdout, /private=/);
  for (const url of ["file://example.invalid/test.jpg", "//example.invalid/test.jpg"]) {
    const result = run("--cover", url);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /Use a local file/);
  }
});
