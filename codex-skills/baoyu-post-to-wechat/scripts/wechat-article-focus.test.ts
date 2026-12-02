import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import { spawnSync } from "node:child_process";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const articleScript = fs.readFileSync(path.join(__dirname, "wechat-article.ts"), "utf8");

test("browser article paste uses CDP-targeted paste instead of global macOS keystrokes", () => {
  assert.equal(
    articleScript.includes('tell application "System Events" to keystroke "v" using command down'),
    false,
  );
});

test("browser article publishing verifies the title before saving drafts", () => {
  assert.match(articleScript, /verifyTitleUnchangedBeforeSave/);
  assert.match(articleScript, /Title was modified during paste/);
});

test("browser article body insertion does not paste HTML through the active form field", () => {
  assert.match(articleScript, /insertHtmlIntoEditorFromFile/);
  assert.doesNotMatch(articleScript, /await copyHtmlFromBrowser\(cdp, effectiveHtmlFile, contentImages\)/);
});

test("browser article body operations target the body ProseMirror, not the title ProseMirror", () => {
  assert.match(articleScript, /BODY_EDITOR_SELECTOR = '\.rich_media_content \.ProseMirror'/);
  assert.doesNotMatch(articleScript, /clickElement\(session, '\\.ProseMirror'\)/);
});

test("browser article reuses the selected account Chrome profile before launching", () => {
  assert.match(articleScript, /await findExistingChromeDebugPort\(profileDir\)/);
});

test("browser article inserts inline images through WeChat local upload instead of clipboard paste", () => {
  assert.match(articleScript, /uploadImageThroughFileInput/);
  assert.match(articleScript, /DOM\.setFileInputFiles/);
  assert.doesNotMatch(articleScript, /await copyImageToClipboard\(img\.localPath\)/);
});

test("browser article uploads original images before fallback processing", () => {
  const rawUploadIndex = articleScript.indexOf("await uploadImagePathThroughFileInput(session, absolutePath, beforeCount)");
  const fallbackIndex = articleScript.indexOf("const fallback = await prepareFallbackWechatBodyImageUpload(absolutePath)");

  assert.notEqual(rawUploadIndex, -1);
  assert.notEqual(fallbackIndex, -1);
  assert.ok(rawUploadIndex < fallbackIndex);
  assert.match(articleScript, /prepareWechatBodyImageUpload/);
  assert.match(articleScript, /Raw image upload failed, retrying with fallback processing/);
});

test("browser article waits for a saved draft appmsgid before reporting success", () => {
  assert.match(articleScript, /waitForDraftSaved/);
  assert.match(articleScript, /appmsgid/);
  assert.doesNotMatch(articleScript, /Waiting for save confirmation/);
});


test("article preview stops before account I/O and explicit draft save reaches it", (t) => {
  const fixtureDir = fs.mkdtempSync(path.join(os.tmpdir(), "wechat-preview-offline-"));
  const html = '<title>Local fixture</title><p>Preview only</p>';
  const files = {
    "preview fixture.html": html,
    "wechat-article.ts": articleScript,
    "cdp.ts": `
      export function findExistingChromeDebugPort() { throw new Error("CDP boundary reached"); }
      export { findExistingChromeDebugPort as launchChrome, findExistingChromeDebugPort as tryConnectExisting };
      export { findExistingChromeDebugPort as getPageSession, findExistingChromeDebugPort as waitForNewTab };
      export { findExistingChromeDebugPort as clickElement, findExistingChromeDebugPort as typeText };
      export { findExistingChromeDebugPort as evaluate, findExistingChromeDebugPort as sleep };
      export { findExistingChromeDebugPort as getAccountProfileDir };
    `,
    "wechat-extend-config.ts": "export const loadWechatExtendConfig = () => null; export const resolveAccount = () => ({});",
    "wechat-image-processor.ts": "export function prepareWechatBodyImageUpload() { throw new Error('upload boundary reached'); }",
  };
  for (const [name, data] of Object.entries(files)) {
    fs.writeFileSync(path.join(fixtureDir, name), data);
  }
  t.after(() => {
    for (const name of Object.keys(files)) fs.unlinkSync(path.join(fixtureDir, name));
    fs.rmdirSync(fixtureDir);
  });

  const source = path.join(fixtureDir, "preview fixture.html");
  const args = [path.join(fixtureDir, "wechat-article.ts"), "--html", source];
  const options = { cwd: fixtureDir, encoding: "utf-8", timeout: 5000 } as const;
  const preview = spawnSync(process.execPath, args, options);
  assert.equal(preview.status, 0, preview.stderr);
  const result = JSON.parse(preview.stdout.trim().split(/\r?\n/).at(-1)!);
  assert.equal(result.status, "preview");
  assert.equal(result.previewPath, source);
  assert.equal(result.title, "Local fixture");
  assert.equal(fs.readFileSync(source, "utf-8"), html);

  const draft = spawnSync(process.execPath, [...args, "--submit"], options);
  assert.equal(draft.status, 1);
  assert.match(draft.stderr, /CDP boundary reached/);
  assert.doesNotMatch(draft.stdout, /draft_saved/);
});
