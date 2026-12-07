import { lstatSync, readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, join, relative, isAbsolute } from "node:path";
import { createRequire } from "node:module";
import { Agent } from "node:https";
import { X509Certificate } from "node:crypto";
import { URL, fileURLToPath } from "node:url";
import process from "node:process";
import console from "node:console";
import { createLogger, defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The pnpm store sits outside the app root; only the editor icon font is served from it.
export const bpmnFontDirectory = join(dirname(realpathSync(createRequire(import.meta.url).resolve("bpmn-js/package.json"))),
  "dist", "assets", "bpmn-font", "font");

export const localOrigins = {
  web: "https://localhost:19443",
  api: "https://localhost:19444",
  issuer: "https://localhost:19445/realms/local-acceptance-manual",
};

function hasLocalAuthority(request) {
  const raw = request.rawHeaders;
  if (!Array.isArray(raw) || raw.length % 2 || raw.some(value => typeof value !== "string")) return false;
  const counts = { host: 0, ":authority": 0 };
  for (let i = 0; i < raw.length; i += 2) {
    const name = raw[i].toLowerCase();
    if (name === "host" || name === ":authority") {
      if (++counts[name] > 1 || raw[i + 1] !== "localhost:19443") return false;
    }
  }
  // Node may discard duplicate Host values from headers; rawHeaders must agree.
  for (const name of ["host", ":authority"]) {
    const value = request.headers[name];
    if (value !== undefined && value !== "localhost:19443") return false;
    if (counts[name] !== Number(value !== undefined)) return false;
  }
  if (request.httpVersionMajor === 1) return counts.host === 1 && counts[":authority"] === 0;
  if (request.httpVersionMajor === 2) {
    return request.headers[":scheme"] === "https" && counts.host + counts[":authority"] > 0;
  }
  return false;
}

function localRequestDenial(request) {
  const headers = request.headers;
  if (!hasLocalAuthority(request)) return "HOST";
  const origin = headers.origin;
  const site = headers["sec-fetch-site"];
  if (site !== undefined && !["same-origin", "same-site", "cross-site", "none"].includes(site)) return "FETCH_SITE";
  const safe = request.method === "GET" || request.method === "HEAD";
  const path = request.url?.split("?", 1)[0];
  const navigation = safe && headers["sec-fetch-mode"] === "navigate"
    && headers["sec-fetch-dest"] === "document";
  // Only the public login document may receive an opaque/IdP redirect Origin.
  // This never grants API, iframe, fetch or write access to either origin.
  if (navigation && site !== undefined && path === "/login"
    && (origin === "null" || origin === new URL(localOrigins.issuer).origin)) return;
  if (origin !== undefined && origin !== localOrigins.web) return "ORIGIN";
  if (!safe) return origin === localOrigins.web && (site === undefined || site === "same-origin")
    ? undefined : "WRITE_CONTEXT";
  if (site === undefined || site === "same-origin") return;
  // Address-bar/link navigation may have no Origin. Other cross-site reads,
  // including same-site requests from a different local port, remain denied.
  if (origin === undefined && navigation && path?.startsWith("/")
    && !path.startsWith("//") && !/^\/api(?:\/|$)/.test(path)) return;
  return "READ_CONTEXT";
}

export const localAssetNames = new Set([
  "test.svg", "db.svg", "dashboard-doc.svg", "dashboard-wrench.svg", "dashboard-grid.svg",
  "dashboard-bell.svg", "logo.png", "send.svg", "dashboard-cart.svg", "setting.svg",
  "avatar.png", "dashboard-agent.svg", "dashboard-doc-amber.svg", "bell.svg", "dashboard-db.svg",
  "dashboard-doc-purple.svg", "agent.svg", "dashboard-send.svg", "shield.svg", "dashboard-shield.svg",
  "home.svg", "search.svg", "grid.svg",
]);

export function localAsset(path) {
  const name = path.slice("/assets/".length);
  if (!path.startsWith("/assets/") || !localAssetNames.has(name)) throw new Error("asset_denied");
  const file = fileURLToPath(new URL("./public/assets/" + name, import.meta.url));
  if (lstatSync(file).isSymbolicLink() || realpathSync(file) !== file || !statSync(file).isFile()) {
    throw new Error("asset_denied");
  }
  return { body: readFileSync(file), type: name.endsWith(".svg") ? "image/svg+xml" : "image/png" };
}

export function checkedTLSPaths(certificate, privateKey) {
  const root = realpathSync(fileURLToPath(new URL(".", import.meta.url)));
  const paths = [certificate, privateKey].map(path => {
    if (lstatSync(path).isSymbolicLink()) throw new Error("tls_symlink_denied");
    const resolved = realpathSync(path);
    const within = relative(root, resolved);
    if (within === "" || (!within.startsWith("..") && !isAbsolute(within))
      || !statSync(resolved).isFile()) throw new Error("tls_web_exposure_denied");
    return resolved;
  });
  const info = statSync(paths[1]);
  if (paths[0] === paths[1] || info.uid !== process.getuid?.() || (info.mode & 0o077) !== 0) {
    throw new Error("private_tls_key_permissions_required");
  }
  return [paths[0], paths[1]];
}

// One finite line: the error class and message with every path, URL and long token removed.
export function describeFailure(value) {
  const name = value instanceof Error ? value.name : "message";
  const text = String(value instanceof Error ? value.message : value).split("\n", 1)[0];
  return `${name}: ${text.replace(/https?:\/\/\S+/g, "<url>").replace(/(?:[A-Za-z]:)?[\\/][^\s"']+/g, "<path>").replace(/[A-Za-z0-9_-]{40,}/g, "<token>").slice(0, 200)}`;
}

export function localConfig(cert, key) {
  const certificate = new X509Certificate(cert);
  if (certificate.checkHost("localhost") !== "localhost"
    || Date.parse(certificate.validFrom) > Date.now()
    || Date.parse(certificate.validTo) <= Date.now()) {
    throw new Error("local_https_certificate_unavailable");
  }
  const logger = createLogger("warn");
  // Vite/proxy errors otherwise include raw request URLs and filesystem paths.
  logger.error = (message, options) => console.error("local_web_operation_failed", describeFailure(options?.error ?? message));
  logger.warn = message => console.warn("local_web_warning", describeFailure(message));
  logger.warnOnce = logger.warn;
  const agent = new Agent({
    rejectUnauthorized: true,
    servername: "localhost",
    family: 4,
    lookup: (_hostname, _options, callback) => callback(null, "127.0.0.1", 4),
  });
  return {
    root: fileURLToPath(new URL(".", import.meta.url)),
    publicDir: false,
    envDir: false,
    envPrefix: "LOCAL_PUBLIC_UNUSED_",
    customLogger: logger,
    define: {
      "import.meta.env.VITE_DATA_MODE": JSON.stringify("api"),
      "import.meta.env.VITE_API_BASE_URL": JSON.stringify("/api"),
      "import.meta.env.VITE_OIDC_ISSUER": JSON.stringify(localOrigins.issuer),
      "import.meta.env.VITE_OIDC_CLIENT_ID": JSON.stringify("local-acceptance-web"),
      "import.meta.env.VITE_OIDC_ALLOW_LOOPBACK": JSON.stringify("false"),
    },
    plugins: [react(), {
      name: "local-acceptance-origin",
      configureServer(server) {
        server.middlewares.use((request, response, next) => {
          response.setHeader("Cache-Control", "private, no-store");
          response.setHeader("Pragma", "no-cache");
          response.setHeader("Expires", "0");
          const denial = localRequestDenial(request);
          if (denial) {
            response.writeHead(403);
            response.end("local_origin_denied");
            return;
          }
          if (request.url?.startsWith("/assets/")) {
            try {
              const asset = localAsset(request.url);
              if (request.method !== "GET" && request.method !== "HEAD") throw new Error();
              response.writeHead(200, { "Content-Type": asset.type, "X-Content-Type-Options": "nosniff" });
              response.end(request.method === "HEAD" ? undefined : asset.body);
            } catch {
              response.writeHead(404);
              response.end("local_asset_unavailable");
            }
            return;
          }
          next();
        });
      },
    }],
    server: {
      host: "127.0.0.1", port: 19443, strictPort: true,
      allowedHosts: ["localhost"], cors: false,
      https: { cert, key, minVersion: "TLSv1.2" },
      // Denied patterns match absolute paths. A runtime build may itself live below a `.local`
      // directory, so `.local` is only denied inside the served root, never in the path leading to it.
      fs: { strict: true, allow: [fileURLToPath(new URL(".", import.meta.url)), bpmnFontDirectory],
        deny: ["**/.env*", fileURLToPath(new URL(".", import.meta.url)) + "**/.local/**", "**/*.pem", "**/*.key", "**/.git/**"] },
      proxy: {
        "^/api(?:/|$)": {
          target: localOrigins.api, changeOrigin: true, secure: true, agent,
          followRedirects: false,
          configure(proxy) {
            proxy.on("error", (error, request, response) => {
              // One finite line per upstream failure: time, method, path without query, error code only.
              const path = String(request?.url ?? "").split("?")[0].slice(0, 200);
              const code = /^[A-Z0-9_]{1,40}$/.test(String(error?.code ?? "")) ? error.code : "UNKNOWN";
              console.error(`local_api_proxy_error ${new Date().toISOString()} ${request?.method ?? "-"} ${path} ${code}`);
              if ("writeHead" in response && !response.headersSent) {
                response.writeHead(502, { "Cache-Control": "private, no-store",
                  "Pragma": "no-cache", "Expires": "0", "Content-Type": "application/json" });
                response.end(JSON.stringify({ code: "local_api_unavailable" }));
              }
            });
          },
          rewrite: path => path.replace(/^\/api(?=\/|$)/, "") || "/",
        },
      },
    },
  };
}

export default defineConfig(() => {
  try {
    if (process.env.LOCAL_ACCEPTANCE_LAUNCH_MODE !== "strict"
      || ["DEBUG", "NODE_DEBUG", "NODE_DEBUG_NATIVE", "NODE_OPTIONS", "SSLKEYLOGFILE",
        "NODE_TLS_REJECT_UNAUTHORIZED"].some(name => name in process.env)
      || process.execArgv.some(value => /^--(?:inspect|require|import|eval|loader)/.test(value))) {
      throw new Error();
    }
    const certificate = process.env.LOCAL_ACCEPTANCE_CERTIFICATE;
    const privateKey = process.env.LOCAL_ACCEPTANCE_PRIVATE_KEY;
    if (!certificate || !privateKey) throw new Error();
    const [certPath, keyPath] = checkedTLSPaths(certificate, privateKey);
    return localConfig(readFileSync(certPath), readFileSync(keyPath));
  } catch {
    throw new Error("explicit_local_https_certificate_required");
  }
});
