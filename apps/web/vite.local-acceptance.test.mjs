import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import console from "node:console";
import { chmodSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Buffer } from "node:buffer";

vi.mock("node:crypto", () => ({ X509Certificate: class {
  checkHost() { return "localhost"; }
  validFrom = "Jan 1 2020 GMT";
  validTo = "Jan 1 2100 GMT";
} }));

const { describeFailure, localConfig, localOrigins, localAsset, localAssetNames, checkedTLSPaths, bpmnFontDirectory } = await import("./vite.local-acceptance.config.mjs");
const folders = [];
beforeEach(() => { vi.spyOn(console, "info").mockImplementation(() => {}); });
afterEach(() => { for (const path of folders.splice(0)) rmSync(path, { recursive: true }); vi.restoreAllMocks(); });

function configuration() { return localConfig(Buffer.from("synthetic cert double"), Buffer.from("synthetic key double")); }

function entry(request) {
  let middleware;
  configuration().plugins.find(plugin => plugin.name === "local-acceptance-origin")
    .configureServer({ middlewares: { use(value) { middleware = value; } } });
  const headers = {};
  const response = { setHeader(name, value) { headers[name] = value; }, writeHead: vi.fn(), end: vi.fn() };
  const next = vi.fn();
  middleware({ httpVersionMajor: 1, rawHeaders: Object.entries(request.headers)
    .filter(([, value]) => value !== undefined).flat(), ...request }, response, next);
  return { headers, response, next };
}

const navigationHeaders = { host: "localhost:19443", "sec-fetch-mode": "navigate",
  "sec-fetch-dest": "document", "sec-fetch-site": "same-site" };

describe("closed local Vite profile", () => {
  it("logs the class and a message with no path, URL or token", () => {
    const text = describeFailure(new Error('The request id "/Users/me/.local/x/index.html" is outside https://localhost:1/a?token=' + "a".repeat(50)));
    expect(text).toBe("Error: The request id \"<path>\" is outside <url>");
    expect(describeFailure("warn \\\\server\\share")).toBe("message: warn <path>");
    expect(describeFailure(new Error("x".repeat(500))).length).toBeLessThanOrEqual(206);
  });
  it("denies .local only inside the served root so a build below .local can be served", () => {
    const { deny, allow } = configuration().server.fs;
    const root = allow[0];
    expect(deny).toContain(root + "**/.local/**");
    expect(deny).not.toContain("**/.local/**");
    for (const secret of ["**/.env*", "**/*.pem", "**/*.key", "**/.git/**"]) expect(deny).toContain(secret);
  });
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
  it("never records or reflects secret-bearing request material after diagnostic removal", () => {
    const sentinel = "private-sentinel-must-not-appear";
    const result = entry({ method: "GET", url: "/login?code=" + sentinel, headers: {
      ...navigationHeaders, origin: "https://outside.invalid/" + sentinel,
      referer: "https://localhost:19445/?code=" + sentinel, cookie: sentinel,
      authorization: "Bearer " + sentinel, "sec-fetch-site": sentinel,
    } });
    expect(console.info).not.toHaveBeenCalled();
    expect(result.response.end).toHaveBeenCalledWith("local_origin_denied");
    expect(JSON.stringify([console.info.mock.calls, result.headers, result.response.end.mock.calls])).not.toContain(sentinel);
    expect(result.headers["X-Local-Entry-Revision"]).toBeUndefined();
  });
  it("removes diagnostic logging and revision headers for accepted and repeated denied requests", () => {
    let middleware;
    configuration().plugins.find(plugin => plugin.name === "local-acceptance-origin")
      .configureServer({ middlewares: { use(value) { middleware = value; } } });
    const response = { setHeader: vi.fn(), writeHead: vi.fn(), end: vi.fn() };
    for (let i = 0; i < 12; i++) middleware({ method: "GET", url: "/login", headers: {} }, response, vi.fn());
    expect(console.info).not.toHaveBeenCalled();
    const accepted = entry({ method: "GET", url: "/login", headers: { host: "localhost:19443" } });
    expect(accepted.next).toHaveBeenCalledOnce();
    expect(accepted.headers["X-Local-Entry-Revision"]).toBeUndefined();
  });
  it.each([
    ["HTTP/1 Host", 1, { host: "localhost:19443" }],
    ["HTTP/2 authority", 2, { ":authority": "localhost:19443", ":scheme": "https" }],
    ["HTTP/2 Host fallback", 2, { host: "localhost:19443", ":scheme": "https" }],
    ["HTTP/2 matching fields", 2, { host: "localhost:19443", ":authority": "localhost:19443", ":scheme": "https" }],
  ])("accepts exact %s without mutating headers", (_name, httpVersionMajor, headers) => {
    const original = { ...headers };
    const result = entry({ method: "GET", url: "/login", httpVersionMajor, headers });
    expect(result.next).toHaveBeenCalledOnce();
    expect(headers).toEqual(original);
  });
  const authorities = [
    ...[undefined, "", "127.0.0.1:19443", "[::1]:19443", "localhost", "localhost:19444", "localhost:19445", "localhost.:19443", "LOCALHOST:19443", "localhost:19443.evil.invalid", "localhost:19443, localhost:19443", ["localhost:19443"]].flatMap(value => [
      ["h1 " + value, 1, { host: value }],
      ["h2 " + value, 2, { ":authority": value, ":scheme": "https" }],
    ]),
    ["h2 bad Host", 2, { ":authority": "localhost:19443", host: "evil.invalid", ":scheme": "https" }],
    ["h2 bad authority", 2, { host: "localhost:19443", ":authority": "evil.invalid", ":scheme": "https" }],
    ["h1 pseudo authority", 1, { host: "localhost:19443", ":authority": "localhost:19443" }],
    ["missing protocol", undefined, { host: "localhost:19443" }],
    ["unknown protocol", 3, { ":authority": "localhost:19443", ":scheme": "https" }],
    ["h2 wrong scheme", 2, { ":authority": "localhost:19443", ":scheme": "http" }],
    ["h2 missing scheme", 2, { ":authority": "localhost:19443" }],
  ];
  it.each(authorities)("rejects %s authority before routing", (_name, httpVersionMajor, headers) => {
    const result = entry({ method: "GET", url: "/login", httpVersionMajor, headers });
    expect(result.response.writeHead).toHaveBeenCalledWith(403);
    expect(result.response.end).toHaveBeenCalledWith("local_origin_denied");
    expect(result.next).not.toHaveBeenCalled();
  });
  it.each([
    ["same Host", 1, { host: "localhost:19443" }, ["Host", "localhost:19443", "HOST", "localhost:19443"]],
    ["hidden conflicting Host", 1, { host: "localhost:19443" }, ["Host", "localhost:19443", "host", "evil.invalid"]],
    ["duplicate authority", 2, { ":authority": "localhost:19443", ":scheme": "https" }, [":authority", "localhost:19443", ":authority", "localhost:19443"]],
    ["h2 duplicate Host", 2, { host: "localhost:19443", ":scheme": "https" }, ["Host", "localhost:19443", "host", "localhost:19443"]],
    ["missing raw fields", 1, { host: "localhost:19443" }, []],
    ["mismatched raw value", 1, { host: "localhost:19443" }, ["Host", "evil.invalid"]],
    ["nonstring raw value", 1, { host: "localhost:19443" }, ["Host", ["localhost:19443"]]],
    ["odd raw fields", 1, { host: "localhost:19443" }, ["Host"]],
  ])("rejects %s even when normalized headers hide it", (_name, httpVersionMajor, headers, rawHeaders) => {
    const result = entry({ method: "GET", url: "/login", httpVersionMajor, headers, rawHeaders });
    expect(result.response.writeHead).toHaveBeenCalledWith(403);
    expect(result.next).not.toHaveBeenCalled();
  });
  it("keeps HTTPS, loopback, pinned verified proxy and no automatic public directory", () => {
    const config = configuration();
    expect(config.publicDir).toBe(false);
    expect(config.envDir).toBe(false);
    expect(config.server).toMatchObject({ host: "127.0.0.1", port: 19443, strictPort: true, cors: false,
      https: { minVersion: "TLSv1.2" }, allowedHosts: ["localhost"] });
    expect(config.server.fs.strict).toBe(true);
    expect(config.server.fs.allow).toHaveLength(2);
    expect(config.server.fs.allow[1]).toBe(bpmnFontDirectory);
    expect(bpmnFontDirectory).toMatch(/[/\\]bpmn-js@18\.28\.0[/\\]node_modules[/\\]bpmn-js[/\\]dist[/\\]assets[/\\]bpmn-font[/\\]font$/);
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
    const logged = vi.spyOn(console, "error").mockImplementation(() => undefined);
    failure(Object.assign(new Error("must-not-leak"), { code: "ECONNRESET" }), { method: "POST", url: "/api/v1/human-tasks/abc/actions?token=secret", headers: { authorization: "Bearer secret" } }, response);
    expect(response.end).toHaveBeenLastCalledWith('{"code":"local_api_unavailable"}');
    expect(logged).toHaveBeenCalledTimes(1);
    const line = String(logged.mock.calls[0][0]);
    expect(line).toMatch(/^local_api_proxy_error \d{4}-\d\d-\d\dT[\d:.]+Z POST \/api\/v1\/human-tasks\/abc\/actions ECONNRESET$/);
    expect(line).not.toMatch(/secret|must-not-leak|Bearer/);
    failure(new Error("x"), {}, response);
    expect(String(logged.mock.calls[1][0])).toMatch(/ - {1,2}UNKNOWN$/);
    logged.mockRestore();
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
