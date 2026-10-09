import { afterEach, describe, expect, it, vi } from "vitest";
import { chmodSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Buffer } from "node:buffer";

vi.mock("node:crypto", () => ({ X509Certificate: class {
  checkHost() { return "localhost"; }
  validFrom = "Jan 1 2020 GMT";
  validTo = "Jan 1 2100 GMT";
} }));

const { localConfig, localOrigins, localAsset, localAssetNames, checkedTLSPaths } = await import("./vite.local-acceptance.config.mjs");
const folders = [];
afterEach(() => { for (const path of folders.splice(0)) rmSync(path, { recursive: true }); });

function configuration() { return localConfig(Buffer.from("synthetic cert double"), Buffer.from("synthetic key double")); }

function entry(request) {
  let middleware;
  configuration().plugins.find(plugin => plugin.name === "local-acceptance-origin")
    .configureServer({ middlewares: { use(value) { middleware = value; } } });
  const headers = {};
  const response = { setHeader(name, value) { headers[name] = value; }, writeHead: vi.fn(), end: vi.fn() };
  const next = vi.fn();
  middleware(request, response, next);
  return { headers, response, next };
}

const navigationHeaders = { host: "localhost:19443", "sec-fetch-mode": "navigate",
  "sec-fetch-dest": "document", "sec-fetch-site": "same-site" };

describe("closed local Vite profile", () => {
  it.each([
    ["plain address", "GET", "/login", { host: "localhost:19443" }],
    ["head", "HEAD", "/login", { host: "localhost:19443" }],
    ["external link", "GET", "/login", { ...navigationHeaders, "sec-fetch-site": "cross-site", referer: "https://outside.invalid/" }],
    ["address-bar deep link", "GET", "/dashboard", { ...navigationHeaders, "sec-fetch-site": "none" }],
    ["same-origin API read", "GET", "/api/v1/access/session", { host: "localhost:19443", "sec-fetch-site": "same-origin" }],
    ["same-origin write", "POST", "/api/health", { host: "localhost:19443", origin: localOrigins.web, "sec-fetch-site": "same-origin" }],
    ...["null", "https://localhost:19445"].flatMap(origin => ["GET", "HEAD"].map(method =>
      [origin + " " + method, method, "/login?code=synthetic&state=synthetic", { ...navigationHeaders, origin }])),
  ])("allows %s without broadening any origin allowlist", (_name, method, url, headers) => {
    const result = entry({ method, url, headers });
    expect(result.next).toHaveBeenCalledOnce();
    expect(result.response.writeHead).not.toHaveBeenCalled();
  });
  const denied = [
    ...["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"].flatMap(method =>
      [undefined, "null", "https://localhost:19445", "https://outside.invalid"].map(origin =>
        ["write " + method + " " + origin, method, "/login", { ...navigationHeaders, origin }])),
    ...["/api", "/api/health", "/api/v1/access/session", "/assets/logo.png", "/login/extra", "/login/", "/%6cogin"].flatMap(url =>
      ["null", "https://localhost:19445"].map(origin => ["path " + url + " " + origin, "GET", url, { ...navigationHeaders, origin }])),
    ...[undefined, "", "evil.invalid", "127.0.0.1:19443", "localhost", "localhost:19444", "localhost:19445"].map(host =>
      ["host " + host, "GET", "/login", { ...navigationHeaders, host, origin: "null" }]),
    ...["", "https://outside.invalid", "https://localhost:19445/realms/local-acceptance-manual", "https://localhost:19445.evil.invalid", "https://localhost:19443.evil.invalid", [localOrigins.web], "null, " + localOrigins.web].map(origin =>
      ["origin " + origin, "GET", "/login", { ...navigationHeaders, origin }]),
    ...["sec-fetch-mode", "sec-fetch-dest", "sec-fetch-site"].flatMap(key => [undefined, "unexpected"].map(value =>
      [key + " " + value, "GET", "/login", { ...navigationHeaders, origin: "null", [key]: value }])),
    ...["cors", "no-cors", "websocket"].map(mode =>
      ["mode " + mode, "GET", "/login", { ...navigationHeaders, origin: "null", "sec-fetch-mode": mode }]),
    ...["empty", "iframe", "image"].map(dest =>
      ["destination " + dest, "GET", "/login", { ...navigationHeaders, origin: "https://localhost:19445", "sec-fetch-dest": dest }]),
    ["forged referer", "POST", "/api/health", { ...navigationHeaders, referer: localOrigins.web + "/login" }],
    ["cross-site API navigation", "GET", "/api/health", { ...navigationHeaders, "sec-fetch-site": "cross-site" }],
    ["same-site port fetch", "GET", "/api/health", { host: "localhost:19443", "sec-fetch-site": "same-site", "sec-fetch-mode": "cors" }],
    ["contradictory same-origin write", "POST", "/api/health", { host: "localhost:19443", origin: localOrigins.web, "sec-fetch-site": "cross-site" }],
  ];
  it.each(denied)("rejects %s before routing or proxying", (_name, method, url, headers) => {
    const result = entry({ method, url, headers });
    expect(result.response.writeHead).toHaveBeenCalledWith(403);
    expect(result.response.end).toHaveBeenCalledWith("local_origin_denied");
    expect(result.headers).toMatchObject({ "Cache-Control": "private, no-store", "Pragma": "no-cache", "Expires": "0" });
    expect(result.next).not.toHaveBeenCalled();
  });
  it("keeps HTTPS, loopback, pinned verified proxy and no automatic public directory", () => {
    const config = configuration();
    expect(config.publicDir).toBe(false);
    expect(config.envDir).toBe(false);
    expect(config.server).toMatchObject({ host: "127.0.0.1", port: 19443, strictPort: true, cors: false,
      https: { minVersion: "TLSv1.2" }, allowedHosts: ["localhost"] });
    const proxy = config.server.proxy["^/api(?:/|$)"];
    expect(proxy).toMatchObject({ target: localOrigins.api, secure: true, followRedirects: false });
    expect(proxy.agent.options).toMatchObject({ rejectUnauthorized: true, servername: "localhost" });
    const lookup = vi.fn();
    proxy.agent.options.lookup("localhost", {}, lookup);
    expect(lookup).toHaveBeenCalledWith(null, "127.0.0.1", 4);
    expect(proxy.rewrite("/api/v1/businesses")).toBe("/v1/businesses");
  });
  it("serves exactly the existing assets and rejects traversal, query and key paths", () => {
    expect(localAssetNames.size).toBe(23);
    for (const name of localAssetNames) expect(localAsset("/assets/" + name).body.length).toBeGreaterThan(0);
    for (const path of ["/assets/private-key.pem", "/assets/../logo.png", "/assets/logo.png?secret=bad", "/assets/%2e%2e/key", "/logo.png"]) {
      expect(() => localAsset(path)).toThrow("asset_denied");
    }
  });
  it("applies private no-store before origin denial and fixed proxy failure", () => {
    const config = configuration();
    let middleware;
    config.plugins.find(plugin => plugin.name === "local-acceptance-origin").configureServer({ middlewares: { use(value) { middleware = value; } } });
    const headers = {};
    const response = { setHeader(name, value) { headers[name] = value; }, writeHead: vi.fn(), end: vi.fn() };
    const next = vi.fn();
    middleware({ headers: { host: "evil.invalid" }, url: "/" }, response, next);
    expect(response.writeHead).toHaveBeenCalledWith(403);
    expect(headers).toMatchObject({ "Cache-Control": "private, no-store", "Pragma": "no-cache", "Expires": "0" });
    expect(next).not.toHaveBeenCalled();
    let failure;
    config.server.proxy["^/api(?:/|$)"].configure({ on(event, handler) { expect(event).toBe("error"); failure = handler; } });
    failure(new Error("must-not-leak"), {}, response);
    expect(response.end).toHaveBeenLastCalledWith('{"code":"local_api_unavailable"}');
  });
  it("rejects symlink and publicly readable selected keys before reading their content", () => {
    const folder = mkdtempSync(join(tmpdir(), "synthetic-local-vite-")); folders.push(folder);
    const cert = join(folder, "cert"), key = join(folder, "key"), linked = join(folder, "linked");
    writeFileSync(cert, "not a certificate"); writeFileSync(key, "not a private key", { mode: 0o600 });
    expect(checkedTLSPaths(cert, key)).toEqual([realpathSync(cert), realpathSync(key)]);
    symlinkSync(key, linked);
    expect(() => checkedTLSPaths(cert, linked)).toThrow("tls_symlink_denied");
    chmodSync(key, 0o644);
    expect(() => checkedTLSPaths(cert, key)).toThrow("private_tls_key_permissions_required");
  });
});
