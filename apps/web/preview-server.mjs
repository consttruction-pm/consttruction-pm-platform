import http from "node:http";
import { createReadStream, existsSync, statSync } from "node:fs";
import { isAbsolute, join, normalize, relative, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const host = process.env.HOST || "0.0.0.0";
const port = Number(process.env.PORT || "4173");

const CONTENT_TYPES = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".json", "application/json; charset=utf-8"],
  [".svg", "image/svg+xml"],
  [".png", "image/png"],
  [".jpg", "image/jpeg"],
  [".jpeg", "image/jpeg"],
  [".webp", "image/webp"],
  [".woff", "font/woff"],
  [".woff2", "font/woff2"],
  [".otf", "font/otf"],
  [".ttf", "font/ttf"],
]);

function contentType(file) {
  const dot = file.lastIndexOf(".");
  return CONTENT_TYPES.get(dot >= 0 ? file.slice(dot).toLowerCase() : "") || "application/octet-stream";
}

function within(rootPath, candidate) {
  const rel = relative(rootPath, candidate);
  return rel === "" || (!rel.startsWith(".." + sep) && !isAbsolute(rel));
}

export function resolveRequestFile(requestPath) {
  const pathname = decodeURIComponent(requestPath.split("?")[0]);
  // Reject traversal syntax before normalization so "/../x" cannot be
  // silently normalized back inside the web root.
  if (pathname.split("/").some((segment) => segment === "..")) return null;
  const publicRoot = join(root, "public");
  const distRoot = join(root, "dist");
  const distWebEntry = join(distRoot, "web", "src");
  const distClientSyncEntry = join(distRoot, "client-sync", "src");

  let candidate;

  if (pathname === "/") {
    candidate = join(root, "index.html");
  } else if (pathname === "/enterprise" || pathname === "/enterprise/") {
    // The retired address resolves to the Enterprise document. It must never
    // resolve to the Engineering shell; the HTTP boundary redirects it.
    candidate = join(root, "enterprise.html");
  } else if (pathname === "/app" || pathname === "/app/" || pathname === "/app/index.html") {
    // The workspace entry is a real application shell, not the marketing
    // landing page. It uses absolute asset URLs so it also works at /app/.
    candidate = join(root, "app.html");
  } else if (pathname === "/workbench" || pathname === "/workbench/") {
    // The personal workbench is the single signed-in entry to both environments.
    candidate = join(root, "app.html");
  } else if (pathname === "/cubi" || pathname === "/cubi/" || pathname.startsWith("/cubi/")) {
    // Enterprise Workbench shell; its client router owns every /cubi/* path.
    candidate = join(root, "enterprise.html");
  } else if (pathname === "/identity" || pathname === "/identity/") {
    // The visual-identity environments are their own document. The Engineering
    // shell is never answered here. Both forms serve it because the deployment
    // rewrite can normalize the trailing slash away, and the document addresses
    // its design files absolutely inside the family.
    candidate = join(root, "identity.html");
  } else if (
    pathname.startsWith("/identity/") &&
    !pathname.slice("/identity/".length).includes(".")
  ) {
    // A path-shaped environment deep link (/identity/enterprise) is the same
    // document; the connection bridge turns it into the environment route.
    candidate = join(root, "identity.html");
  } else if (pathname.startsWith("/dist/")) {
    const rest = pathname.slice("/dist/".length);
    candidate = rest.startsWith("web/") || rest.startsWith("client-sync/")
      ? join(distRoot, rest)
      : join(distWebEntry, rest);
  } else if (pathname.startsWith("/client-sync/src/")) {
    candidate = join(distClientSyncEntry, pathname.slice("/client-sync/src/".length));
  } else {
    const relativePath = pathname.replace(/^\/+/, "");
    candidate = join(root, relativePath);
    if (!existsSync(candidate) || !statSync(candidate).isFile()) {
      candidate = join(publicRoot, relativePath);
    }
  }

  // Resolve static public routes such as /platform/ to their index.html file.
  if (existsSync(candidate) && statSync(candidate).isDirectory()) {
    candidate = join(candidate, "index.html");
  }

  const normalized = normalize(candidate);
  if (!within(root, normalized) && !within(distRoot, normalized) && !within(publicRoot, normalized)) {
    return null;
  }
  return normalized;
}

export function startPreviewServer() {
const server = http.createServer((req, res) => {
  try {
    const file = resolveRequestFile(req.url || "/");
    if (!file) {
      res.writeHead(403, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Forbidden");
      return;
    }

    if (!existsSync(file) || !statSync(file).isFile()) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Not Found");
      return;
    }

    res.writeHead(200, {
      "Content-Type": contentType(file),
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    });

    createReadStream(file).pipe(res);
  } catch {
    res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Preview server error");
  }
});

server.listen(port, host, () => {
  console.log(`CUBI Web Preview listening on http://${host === "0.0.0.0" ? "localhost" : host}:${port}`);
});

return server;
}

const entry = process.argv[1] ? pathToFileURL(process.argv[1]).href : "";
if (entry === import.meta.url) startPreviewServer();
