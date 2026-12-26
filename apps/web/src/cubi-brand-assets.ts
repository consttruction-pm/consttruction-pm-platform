/** Single source of truth for the approved CUBI logo across Web, Desktop and Mobile. */
export const CUBI_BRAND_ASSET = "apps/web/public/cubi-platform-logo-primary.svg" as const;
export const CUBI_ASSISTANT_AVATAR_ASSET = "apps/web/public/cubi-assistant-avatar.svg" as const;

/**
 * The two official outputs of one visual identity, installed from the approved
 * artwork set:
 *   light — the transparent lockup (mark + wordmark + tagline) for light surfaces;
 *   dark  — the square pictorial mark for dark surfaces. The dark artwork is a
 *           mark, not an inverted lockup, so the shared component pairs it with
 *           live "CUBI Platform" text to keep the brand identity complete.
 */
export const CUBI_BRAND_LOCKUP_LIGHT_ASSET = "apps/web/public/cubi-logo-lockup-light.png" as const;
export const CUBI_BRAND_MARK_DARK_ASSET = "apps/web/public/cubi-logo-mark-dark.png" as const;

/** Resolve the shared public asset from the compiled Web module, preserving GitHub Pages base paths. */
export function cubiAssistantAvatarUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-assistant-avatar.svg", moduleUrl).href;
}

/**
 * Resolve the canonical logo the same way as the avatar. Landing markup is
 * rendered by JavaScript, so a document-relative path would break on any page
 * that is not served from the site root (for example a Persian language route).
 */
export function cubiPlatformLogoUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-platform-logo-primary.svg", moduleUrl).href;
}

export function cubiBrandLockupLightUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-logo-lockup-light.png", moduleUrl).href;
}

export function cubiBrandMarkDarkUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-logo-mark-dark.png", moduleUrl).href;
}

export type CubiBrandLogoOptions = {
  /** Accessible name for the visible artwork; empty string marks it decorative. */
  alt?: string;
  /** Rendered height in CSS pixels; the width follows each artwork's own ratio. */
  height?: number;
  /**
   * The surface under this artwork is dark by construction (the site footer, the
   * environment chooser), so the pictorial mark plus the live wordmark is the
   * complete identity there whatever the reader's system theme is.
   */
  onDark?: boolean;
};

/**
 * The shared brand component used by every page header and footer. It renders
 * both official outputs and lets `cubi-identity-visual.css` resolve which one is
 * shown: the site's own `data-theme`, then the `onDark` surface, then the system
 * preference for a document that opts into it.
 */
export function cubiBrandLogoMarkup(options: CubiBrandLogoOptions = {}, moduleUrl: string = import.meta.url): string {
  const alt = (options.alt ?? "CUBI Platform").replace(/[&<>"']/g, (character) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]!);
  const height = options.height ?? 48;
  const className = options.onDark ? "cubi-brand-logo is-on-dark" : "cubi-brand-logo";
  return `<span class="${className}" style="--cubi-brand-h:${height}px">` +
    `<img class="cubi-brand-lockup" src="${cubiBrandLockupLightUrl(moduleUrl)}" alt="${alt}" width="486" height="210">` +
    `<img class="cubi-brand-mark" src="${cubiBrandMarkDarkUrl(moduleUrl)}" alt="" width="192" height="192">` +
    `<span class="cubi-brand-word">CUBI Platform</span></span>`;
}

export const CUBI_BRAND_ASSETS = Object.freeze({ light: CUBI_BRAND_ASSET, dark: CUBI_BRAND_ASSET } as const);
export type CubiBrandVariant = keyof typeof CUBI_BRAND_ASSETS;
export function cubiBrandAsset(_variant: CubiBrandVariant): string { return CUBI_BRAND_ASSET; }

/**
 * The specialised identity banners from the same approved artwork set. Each one
 * is section-scale artwork (exactly 5:4) and is installed only beside copy whose
 * subject it actually illustrates, so no banner repeats across the site and none
 * sits under text or controls.
 */
export const CUBI_BANNER_AI_TECH_ASSET = "apps/web/public/cubi-banner-ai-tech.webp" as const;
export const CUBI_BANNER_ENTERPRISE_ASSET = "apps/web/public/cubi-banner-enterprise.webp" as const;

/** Delivered at the artwork's own ratio; the figure never crops or stretches it. */
export const CUBI_BANNER_SIZE = Object.freeze({ width: 960, height: 768 } as const);

export const CUBI_BANNER_ASSETS = Object.freeze({
  "ai-tech": CUBI_BANNER_AI_TECH_ASSET,
  enterprise: CUBI_BANNER_ENTERPRISE_ASSET,
} as const);
export type CubiBannerAsset = keyof typeof CUBI_BANNER_ASSETS;

export function cubiBannerAiTechUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-banner-ai-tech.webp", moduleUrl).href;
}

export function cubiBannerEnterpriseUrl(moduleUrl: string = import.meta.url): string {
  return new URL("../../../cubi-banner-enterprise.webp", moduleUrl).href;
}

/** Resolve a banner the same way as the brand outputs, preserving base paths. */
export function cubiBannerAssetUrl(asset: CubiBannerAsset, moduleUrl: string = import.meta.url): string {
  return asset === "ai-tech" ? cubiBannerAiTechUrl(moduleUrl) : cubiBannerEnterpriseUrl(moduleUrl);
}

export type CubiBannerFigureOptions = {
  /**
   * Accessible name for the artwork. The installed banners are decorative
   * companions to real headings, so the default is the empty alt that assistive
   * technology expects for a decorative image.
   */
  alt?: string;
  /** Extra class carried beside the shared `cubi-banner-figure` hook. */
  className?: string;
};

/**
 * One shared figure builder for every banner placement: lazy-loaded, decoded
 * asynchronously, and sized by the artwork's own intrinsic ratio so the page
 * cannot shift while the image arrives.
 */
export function cubiBannerFigureMarkup(
  asset: CubiBannerAsset,
  options: CubiBannerFigureOptions = {},
  moduleUrl: string = import.meta.url,
): string {
  const alt = (options.alt ?? "").replace(/[&<>"']/g, (character) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]!);
  const className = `cubi-banner-figure${options.className ? ` ${options.className}` : ""}`;
  return `<figure class="${className}">` +
    `<img src="${cubiBannerAssetUrl(asset, moduleUrl)}" alt="${alt}" ` +
    `width="${CUBI_BANNER_SIZE.width}" height="${CUBI_BANNER_SIZE.height}" loading="lazy" decoding="async"></figure>`;
}

