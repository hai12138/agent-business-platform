# CR-D1-DEPENDENCIES-20261202: agent browser sandbox dependency onboarding

Approved by the user on 2026-12-02 (STAGE-D-DESIGN-20261202 section 10, item 1).

## Direct additions

| Component | Version | License | Published | Source |
|---|---|---|---|---|
| playwright (PyPI) | 1.65.2 | Apache-2.0 | 2026-11-14 | https://pypi.org/project/playwright/1.65.2/ |
| playwright, playwright-core (npm, sandbox image only) | 1.65.2 | Apache-2.0 | same release | `infra/browser-sandbox/package-lock.json` (sha512 integrity recorded) |
| Playwright browser image | v1.65.2-noble | Apache-2.0 + bundled Chromium/Node.js licenses | official MCR image | see digest below |

Locked transitive addition (Python, `apps/api/uv.lock`): greenlet 3.5.6 (MIT AND PSF-2.0, published
2026-09-14, older than 7 days). Existing pins are unchanged; no existing package entry changed.

## Image pin

`mcr.microsoft.com/playwright:v1.65.2-noble@sha256:d25b33f3d4d72b7cdc149823ebe8ced8df5d9cd2ceb543cfc92e1bfac071d2e5`
is the multi-arch index digest read from the registry on 2026-12-02 (`docker buildx imagetools inspect`):
linux/amd64 `sha256:3f936b2fe433744e8e63bb238a2659b9eb1fdd201d7aa65e4c43f2a84726f97c`, linux/arm64
`sha256:84e34788d938177a099ac64088e9419d3c470800a50c0c2ff1244e67136fb17a`. It is recorded in
`infra/images.lock` (index digest) and `infra/images.arm64-dev.lock.json` (arm64 manifest digest) and used in
`infra/browser-sandbox/Dockerfile`.

## Runtime check and fallback

The pulled image contains Node.js 26.14.0, npm and Chromium (Google Chrome for Testing 159.0.8154.6,
`/ms-playwright/chromium-1255`), but **no `playwright` npm package** (global modules: npm, yarn only), so
`playwright run-server` would need a runtime download. The allowed fallback was applied:
`infra/browser-sandbox/Dockerfile` is built FROM the pinned digest and runs `npm ci --ignore-scripts` from
`infra/browser-sandbox/package.json` / `package-lock.json` (exact `playwright 1.65.2`; its only dependency
`playwright-core 1.65.2`; no floating versions, integrity hashes in the lock). `playwright-core` is the same
upstream release and the sole npm addition beyond the approved package. The derived image starts
`playwright run-server` on port 3000 and the platform's Python client connects to it.

## Evidence

- `third_party/evidence/d1/sbom-d1-added-packages.cdx.json`: CycloneDX 1.5 inventory of the additions (locked artifacts, npm integrity, image digests, Node.js and Chromium versions).
- `third_party/evidence/d1/osv-querybatch-request.json` / `osv-querybatch-response.json`: public OSV batch query for PyPI playwright 1.65.2 and greenlet 3.5.6 and npm playwright and playwright-core 1.65.2; no vulnerability records returned (2026-12-02). Chromium and Node.js are not covered by this query (no OSV ecosystem package); they come from the official pinned image and are recorded as residual risk. This is not a release-wide audit.
- `third_party/evidence/d1/licenses/`: installed LICENSE/NOTICE/ThirdPartyNotices files of playwright (PyPI and npm), greenlet, plus the image's Node.js copyright file and the Chromium licence files (`image-chromium-headless-shell-LICENSE` is the full bundled third-party list; Widevine notice), with `SHA256SUMS`. Chromium's about:credits is additionally embedded in `/ms-playwright/chromium-1255/chrome-linux-arm64/resources.pak`.

## Bounds

The Python client only connects to a sandbox; the platform process never launches a browser. The sandbox
runs in its own Docker network, published on 127.0.0.1 only, with no host volumes. Rollback: remove the
`playwright` pin and lock entries, stop and remove the `browser-sandbox` container, delete `infra/browser-sandbox`.
