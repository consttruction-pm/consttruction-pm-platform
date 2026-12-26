import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { CUBI_ASSISTANT_AVATAR_ASSET, CUBI_BANNER_AI_TECH_ASSET, CUBI_BANNER_ENTERPRISE_ASSET, CUBI_BANNER_SIZE, CUBI_BRAND_ASSETS, CUBI_BRAND_ASSET, CUBI_BRAND_LOCKUP_LIGHT_ASSET, CUBI_BRAND_MARK_DARK_ASSET, cubiAssistantAvatarUrl, cubiBannerAssetUrl, cubiBannerEnterpriseUrl, cubiBannerFigureMarkup, cubiBrandAsset, cubiBrandLockupLightUrl, cubiBrandLogoMarkup, cubiBrandMarkDarkUrl } from "./cubi-brand-assets.js";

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

/** Read a WebP's intrinsic size from its VP8/VP8L/VP8X chunk, without a decoder. */
function webpSize(file: URL): { width: number; height: number } {
  const bytes = readFileSync(file);
  assert.equal(bytes.toString("latin1", 0, 4), "RIFF", "webp container signature");
  assert.equal(bytes.toString("latin1", 8, 12), "WEBP", "webp format signature");
  const fourCC = bytes.toString("latin1", 12, 16);
  if (fourCC === "VP8 ") {
    return { width: bytes.readUInt16LE(26) & 0x3fff, height: bytes.readUInt16LE(28) & 0x3fff };
  }
  if (fourCC === "VP8X") {
    return { width: 1 + bytes.readUIntLE(24, 3), height: 1 + bytes.readUIntLE(27, 3) };
  }
  assert.equal(fourCC, "VP8L", "unsupported webp chunk");
  const bits = bytes.readUInt32LE(21);
  return { width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 };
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
  // A host whose surface is dark by construction declares it through the shared
  // component instead of a second stylesheet or a page-local class.
  assert.match(
    cubiBrandLogoMarkup({ alt: "CUBI Platform", onDark: true }, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js"),
    /^<span class="cubi-brand-logo is-on-dark" style="--cubi-brand-h:48px">/,
  );
});

test("theme resolution: the site's own data-theme always wins over the system preference", () => {
  const css = readFileSync(new URL("../public/cubi-identity-visual.css", import.meta.url), "utf8");
  const mediaAt = css.indexOf("@media (prefers-color-scheme: dark)");
  const lightAt = css.indexOf('[data-theme="light"] .cubi-brand-logo');
  const darkAt = css.indexOf('[data-theme="dark"] .cubi-brand-logo');
  assert.ok(mediaAt > 0 && lightAt > mediaAt && darkAt > mediaAt,
    "data-theme rules must come after the media query so the site theme overrides it");
  assert.match(css, /\[data-theme="dark"\] \.cubi-brand-logo > \.cubi-brand-lockup \{ display: none !important; \}/);
  // Both texture configurations derive from one shared marble source.
  assert.equal(css.split("cubi-texture-marble.webp").length - 1, 2, "one texture source referenced by the layer rule and its comment");
  assert.match(css, /--cubi-texture-opacity: 0\.05/);
  assert.match(css, /--cubi-texture-opacity: 0\.12/);
});

test("following the OS theme is opt-in, so a page that paints a light surface keeps the light lockup", () => {
  const css = readFileSync(new URL("../public/cubi-identity-visual.css", import.meta.url), "utf8");
  const mediaAt = css.indexOf("@media (prefers-color-scheme: dark)");
  const blocks = css.split("@media (prefers-color-scheme: dark)").slice(1);
  assert.ok(blocks.length >= 2, "the brand and the texture layer each carry a system-theme branch");
  for (const block of blocks) {
    assert.ok(block.includes('[data-theme="auto"] .cubi-'),
      "every system-theme branch must be gated on a document that opts in with data-theme=\"auto\"");
  }
  // The always-dark surface variant is declared after the theme rules, so the
  // environment chooser and the navy footer keep the mark even when a light site
  // theme is selected: those surfaces are navy in both configurations.
  const surfaceAt = css.indexOf(".cubi-brand-logo.is-on-dark > .cubi-brand-lockup");
  const themeDarkAt = css.indexOf('[data-theme="dark"] .cubi-brand-logo > .cubi-brand-lockup');
  assert.ok(surfaceAt > 0 && themeDarkAt > mediaAt && surfaceAt > themeDarkAt,
    "the always-dark surface variant must be declared after the system branch and the site theme rules");
  assert.match(css, /\.cubi-brand-logo\.is-on-dark > \.cubi-brand-mark \{ display: block !important; \}/);
  assert.match(css, /\.cubi-brand-logo\.is-on-dark > \.cubi-brand-word \{ display: inline-block !important; \}/);
  // No unqualified rule may flip the artwork for a reader whose OS is dark.
  const mediaBody = css.slice(mediaAt, css.indexOf("\n}", mediaAt));
  assert.doesNotMatch(mediaBody, /^\s*\.cubi-brand-logo/m);
  assert.doesNotMatch(mediaBody, /^\s*\.cubi-texture-host\s*\{/m);
});

test("the identity layer outranks the protected header artwork rule instead of editing it", () => {
  const css = readFileSync(new URL("../public/cubi-identity-visual.css", import.meta.url), "utf8");
  const styles = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  // The legacy rule exists in the platform stylesheet and may not be touched; it
  // paints every header image, so without equal weight both brand outputs show.
  assert.match(styles, /\.cubi-exact-brand img,\.cubi-public-header>a:first-child img\{/);
  assert.match(styles, /height:auto;aspect-ratio:1536\/664;object-fit:contain/);
  for (const declaration of [
    /\.cubi-brand-logo > img \{\s*display: block;\s*height: var\(--cubi-brand-h, 48px\) !important;/,
    /\.cubi-brand-logo > \.cubi-brand-lockup \{ display: block !important; \}/,
    /\.cubi-brand-logo > \.cubi-brand-mark \{ display: none !important; \}/,
  ]) assert.match(css, declaration, "brand visibility must be declared with the weight the conflict needs");
  // Each output keeps its own frame: the square mark is never letterboxed inside
  // the wide lockup ratio, and neither is stretched.
  assert.match(css, /\.cubi-brand-logo > \.cubi-brand-lockup \{ aspect-ratio: 486 \/ 210 !important; \}/);
  assert.match(css, /\.cubi-brand-logo > \.cubi-brand-mark \{ aspect-ratio: 1 \/ 1 !important;/);
});

test("the two specialised banners resolve from the shared module and keep their own 5:4 frame", () => {
  assert.equal(CUBI_BANNER_AI_TECH_ASSET, "apps/web/public/cubi-banner-ai-tech.webp");
  assert.equal(CUBI_BANNER_ENTERPRISE_ASSET, "apps/web/public/cubi-banner-enterprise.webp");
  assert.deepEqual(CUBI_BANNER_SIZE, { width: 960, height: 768 });
  assert.equal(
    cubiBannerAssetUrl("ai-tech", "https://owner.github.io/cubi-project/dist/web/src/cubi-brand-assets.js"),
    "https://owner.github.io/cubi-project/cubi-banner-ai-tech.webp",
  );
  assert.equal(
    cubiBannerEnterpriseUrl("https://cubi.example.test/dist/web/src/cubi-brand-assets.js"),
    "https://cubi.example.test/cubi-banner-enterprise.webp",
  );
  for (const file of [
    new URL("../public/cubi-banner-ai-tech.webp", import.meta.url),
    new URL("../public/cubi-banner-enterprise.webp", import.meta.url),
  ]) {
    assert.ok(existsSync(file), `${file} must be present in the Web public directory`);
    const { width, height } = webpSize(file);
    assert.equal(width / height, 960 / 768, "the delivered artwork keeps the installed aspect ratio");
  }
});

test("the shared figure builder emits one lazy decorative figure per placement", () => {
  const figure = cubiBannerFigureMarkup("ai-tech", { className: "cubi-tech-banner" }, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js");
  assert.match(figure, /^<figure class="cubi-banner-figure cubi-tech-banner">/);
  assert.match(figure, /<img src="https:\/\/cubi\.example\.test\/cubi-banner-ai-tech\.webp" alt="" width="960" height="768" loading="lazy" decoding="async">/);
  // Decorative by default, and an authored name is escaped rather than injected.
  assert.equal(cubiBannerFigureMarkup("enterprise", {}, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js").includes('loading="lazy"'), true);
  assert.match(
    cubiBannerFigureMarkup("enterprise", { alt: 'A & "B" <c>' }, "https://cubi.example.test/dist/web/src/cubi-brand-assets.js"),
    /alt="A &amp; &quot;B&quot; &lt;c&gt;"/,
  );
});

test("banners and texture are capped by the identity layer so no placement crowds a control", () => {
  const css = readFileSync(new URL("../public/cubi-identity-visual.css", import.meta.url), "utf8");
  assert.match(css, /\.cubi-banner-figure > img \{\s*display: block;\s*width: 100%;\s*height: auto;/);
  assert.match(css, /\.cubi-tech-copy \.cubi-banner-figure \{\s*width: min\(100%, 340px\);/);
  assert.match(css, /\.cp-env-card \.cubi-banner-figure \{\s*align-self: flex-start;[\s\S]*width: min\(100%, 268px\);/);
  // A dark band keeps a dark marble configuration in both themes, decided after the theme rules.
  const darkHostAt = css.indexOf(".cubi-texture-host.is-on-dark");
  const themeDarkAt = css.indexOf('[data-theme="dark"] .cubi-texture-host');
  assert.ok(darkHostAt > themeDarkAt, "the dark-surface configuration must come after the theme configurations");
  assert.match(css, /\.cubi-texture-host\.is-on-dark \{\s*--cubi-texture-opacity: 0\.18;\s*--cubi-texture-filter: brightness\(2\.6\)/);
});

test("static page generator carries the same brand component contract as the shared module", () => {
  const generator = readFileSync(new URL("../scripts/generate-public-pages.mjs", import.meta.url), "utf8");
  for (const token of [
    "cubi-brand-logo", "cubi-brand-lockup", "cubi-brand-mark", "cubi-brand-word",
    "cubi-logo-lockup-light.png", "cubi-logo-mark-dark.png", "cubi-identity-visual.css",
    '<section class="cubi-public-hero cubi-texture-host is-on-dark">',
  ]) {
    assert.ok(generator.includes(token), `the generator template must keep ${token} in lockstep with the shared module`);
  }
});
