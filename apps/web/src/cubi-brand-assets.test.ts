import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { CUBI_ASSISTANT_AVATAR_ASSET, CUBI_BRAND_ASSETS, CUBI_BRAND_ASSET, CUBI_BRAND_LOCKUP_LIGHT_ASSET, CUBI_BRAND_MARK_DARK_ASSET, cubiAssistantAvatarUrl, cubiBrandAsset, cubiBrandLockupLightUrl, cubiBrandLogoMarkup, cubiBrandMarkDarkUrl } from "./cubi-brand-assets.js";

test("all client variants resolve to one canonical approved CUBI logo", () => {
  assert.equal(CUBI_BRAND_ASSET, "apps/web/public/cubi-platform-logo-primary.svg");
  assert.equal(cubiBrandAsset("light"), CUBI_BRAND_ASSET);
  assert.equal(cubiBrandAsset("dark"), CUBI_BRAND_ASSET);
  assert.equal(CUBI_BRAND_ASSETS.light, CUBI_BRAND_ASSETS.dark);
});

 test("homepage canonical URL stays relative for GitHub Pages project paths", async () => {
  const { readFileSync } = await import("node:fs");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /<link rel="canonical" href="\.\/"\s*\/>/);
  assert.doesNotMatch(html, /<link rel="canonical" href="\/"\s*\/>/);
});

test("assistant avatar URL resolves from compiled Web assets and preserves GitHub Pages project paths", () => {
  assert.equal(CUBI_ASSISTANT_AVATAR_ASSET, "apps/web/public/cubi-assistant-avatar.svg");
  assert.equal(
    cubiAssistantAvatarUrl("https://cubi.example.test/dist/web/src/cubi-brand-assets.js"),
    "https://cubi.example.test/cubi-assistant-avatar.svg",
  );
  assert.equal(
    cubiAssistantAvatarUrl("https://owner.github.io/cubi-project/dist/web/src/cubi-brand-assets.js"),
    "https://owner.github.io/cubi-project/cubi-assistant-avatar.svg",
  );
  const asset = new URL("../public/cubi-assistant-avatar.svg", import.meta.url);
  assert.ok(existsSync(asset), "shared avatar SVG must be present in the Web public directory");
  assert.match(readFileSync(asset, "utf8"), /<title id="title">CUBI AI Project Assistant<\/title>/);
  const svg = readFileSync(asset, "utf8");
  assert.match(svg, /Cubi, the friendly construction project assistant from the approved CUBI avatar artwork/i);
  assert.match(svg, /class="day"/);
  assert.match(svg, /class="night"/);
  assert.match(svg, /prefers-color-scheme: dark/);
  assert.equal(svg.split("data:image/jpeg;base64,").length - 1, 2, "approved day and night artwork must both be embedded");
});

function pngSize(file: URL): { width: number; height: number } {
  const bytes = readFileSync(file);
  return { width: bytes.readUInt32BE(16), height: bytes.readUInt32BE(20) };
}

test("the two official outputs of one identity resolve from the shared module and exist as approved files", () => {
  assert.equal(CUBI_BRAND_LOCKUP_LIGHT_ASSET, "apps/web/public/cubi-logo-lockup-light.png");
  assert.equal(CUBI_BRAND_MARK_DARK_ASSET, "apps/web/public/cubi-logo-mark-dark.png");
  assert.notEqual(CUBI_BRAND_LOCKUP_LIGHT_ASSET, CUBI_BRAND_MARK_DARK_ASSET);
  assert.equal(
    cubiBrandLockupLightUrl("https://owner.github.io/cubi-project/dist/web/src/cubi-brand-assets.js"),
    "https://owner.github.io/cubi-project/cubi-logo-lockup-light.png",
  );
  assert.equal(
    cubiBrandMarkDarkUrl("https://cubi.example.test/dist/web/src/cubi-brand-assets.js"),
    "https://cubi.example.test/cubi-logo-mark-dark.png",
  );
  const lockup = new URL("../public/cubi-logo-lockup-light.png", import.meta.url);
  const mark = new URL("../public/cubi-logo-mark-dark.png", import.meta.url);
  assert.ok(existsSync(lockup), "the light lockup must be present in the Web public directory");
  assert.ok(existsSync(mark), "the dark pictorial mark must be present in the Web public directory");
});

test("brand artwork keeps each file's own aspect ratio so nothing is ever stretched", () => {
  // 972x420 approved lockup artwork, delivered at exactly 81:35; the mark is square.
  assert.deepEqual(pngSize(new URL("../public/cubi-logo-lockup-light.png", import.meta.url)), { width: 486, height: 210 });
  assert.deepEqual(pngSize(new URL("../public/cubi-logo-mark-dark.png", import.meta.url)), { width: 192, height: 192 });
  const markup = cubiBrandLogoMarkup({}, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js");
  assert.match(markup, /class="cubi-brand-lockup"[^>]*width="486" height="210"/);
  assert.match(markup, /class="cubi-brand-mark"[^>]*width="192" height="192"/);
});

test("the shared brand component renders both outputs and completes the dark mark with live text", () => {
  const markup = cubiBrandLogoMarkup({ alt: "CUBI Platform" }, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js");
  assert.match(markup, /class="cubi-brand-logo"/);
  assert.match(markup, /class="cubi-brand-lockup"[^>]*alt="CUBI Platform"/);
  assert.match(markup, /class="cubi-brand-mark"[^>]*alt=""/);
  assert.match(markup, /class="cubi-brand-word">CUBI Platform</);
  // The light lockup already carries the wordmark, so its image keeps the name
  // and the live word is only the dark companion.
  assert.doesNotMatch(markup, /class="cubi-brand-mark"[^>]*alt="CUBI Platform"/);
});

test("theme resolution: the site's own data-theme always wins over the system preference", () => {
  const css = readFileSync(new URL("../public/cubi-identity-visual.css", import.meta.url), "utf8");
  const mediaAt = css.indexOf("@media (prefers-color-scheme: dark)");
  const lightAt = css.indexOf('[data-theme="light"] .cubi-brand-logo');
  const darkAt = css.indexOf('[data-theme="dark"] .cubi-brand-logo');
  assert.ok(mediaAt > 0 && lightAt > mediaAt && darkAt > mediaAt,
    "data-theme rules must come after the media query so the site theme overrides it");
  assert.match(css, /\[data-theme="dark"\] \.cubi-brand-logo > \.cubi-brand-lockup \{ display: none; \}/);
  // Both texture configurations derive from one shared marble source.
  assert.equal(css.split("cubi-texture-marble.webp").length - 1, 2, "one texture source referenced by the layer rule and its comment");
  assert.match(css, /--cubi-texture-opacity: 0\.07/);
  assert.match(css, /--cubi-texture-opacity: 0\.12/);
});

test("static page generator carries the same brand component contract as the shared module", () => {
  const generator = readFileSync(new URL("../scripts/generate-public-pages.mjs", import.meta.url), "utf8");
  for (const token of [
    "cubi-brand-logo", "cubi-brand-lockup", "cubi-brand-mark", "cubi-brand-word",
    "cubi-logo-lockup-light.png", "cubi-logo-mark-dark.png", "cubi-identity-visual.css",
  ]) {
    assert.ok(generator.includes(token), `the generator template must keep ${token} in lockstep with the shared module`);
  }
});
