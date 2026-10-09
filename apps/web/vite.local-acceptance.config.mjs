import { lstatSync, readFileSync, realpathSync, statSync } from "node:fs";
import { relative, isAbsolute } from "node:path";
import { Agent } from "node:https";
import { X509Certificate } from "node:crypto";
import { URL, fileURLToPath } from "node:url";
import process from "node:process";
import console from "node:console";
import { createLogger, defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export const localOrigins = {
  web: "https://localhost:19443",
  api: "https://localhost:19444",
  issuer: "https://localhost:19445/realms/local-acceptance-manual",
};

function localRequestAllowed(request) {
  const headers = request.headers;
  if (headers.host !== "localhost:19443") return false;
  const origin = headers.origin;
  const site = headers["sec-fetch-site"];
  if (site !== undefined && !["same-origin", "same-site", "cross-site", "none"].includes(site)) return false;
  const safe = request.method === "GET" || request.method === "HEAD";
  const path = request.url?.split("?", 1)[0];
  const navigation = safe && headers["sec-fetch-mode"] === "navigate"
    && headers["sec-fetch-dest"] === "document";
  // Only the public login document may receive an opaque/IdP redirect Origin.
  // This never grants API, iframe, fetch or write access to either origin.
  if (navigation && site !== undefined && path === "/login"
    && (origin === "null" || origin === new URL(localOrigins.issuer).origin)) return true;
  if (origin !== undefined && origin !== localOrigins.web) return false;
  if (!safe) return origin === localOrigins.web && (site === undefined || site === "same-origin");
  if (site === undefined || site === "same-origin") return true;
  // Address-bar/link navigation may have no Origin. Other cross-site reads,
  // including same-site requests from a different local port, remain denied.
  return origin === undefined && navigation && path?.startsWith("/")
    && !path.startsWith("//") && !/^\/api(?:\/|$)/.test(path);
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

export function localConfig(cert, key) {
  const certificate = new X509Certificate(cert);
  if (certificate.checkHost("localhost") !== "localhost"
    || Date.parse(certificate.validFrom) > Date.now()
    || Date.parse(certificate.validTo) <= Date.now()) {
    throw new Error("local_https_certificate_unavailable");
  }
  const logger = createLogger("warn");
  // Vite/proxy errors otherwise include raw request URLs and filesystem paths.
  logger.error = () => console.error("local_web_operation_failed");
  logger.warn = () => console.warn("local_web_warning");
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
          if (!localRequestAllowed(request)) {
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
      fs: { strict: true, allow: [fileURLToPath(new URL(".", import.meta.url))],
        deny: ["**/.env*", "**/.local/**", "**/*.pem", "**/*.key", "**/.git/**"] },
      proxy: {
        "^/api(?:/|$)": {
          target: localOrigins.api, changeOrigin: true, secure: true, agent,
          followRedirects: false,
          configure(proxy) {
            proxy.on("error", (_error, _request, response) => {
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
