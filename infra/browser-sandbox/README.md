# Agent browser sandbox (Stage D1)

Playwright server for the agent browser tools. Optional: nothing starts it unless configured.

- Build/start: `docker compose -f infra/browser-sandbox/compose.yaml up -d` (image derived from the digest-pinned
  `mcr.microsoft.com/playwright:v1.65.2-noble`, `npm ci` from `package-lock.json`).
- Network: own bridge network `sandbox` (no platform service shares it); published only on
  `127.0.0.1:${BROWSER_SANDBOX_PORT:-19460}`; `host.docker.internal` / `gateway.docker.internal` resolve to
  `0.0.0.0`; no host volumes (ephemeral `/tmp` tmpfs); read-only root, all capabilities dropped.
- Platform side: set `BROWSER_SANDBOX_ENDPOINT=ws://127.0.0.1:19460/` (and optionally `BROWSER_OWN_HOSTS`, a
  comma list of platform hostnames the browser must never reach) in the API/worker environment. With no endpoint the
  `browser` base capability offers no tools. For `start-platform`, add the container name
  (`agent-browser-sandbox-browser-sandbox-1`) to the profile's `docker.containers` so it starts and stops with
  the platform; leaving it out keeps the sandbox disabled.
- Every browser request (navigations, redirect hops, subresources, WebSockets) is checked by the platform-side
  guard (`agent_platform_api/browser/guard.py`); service workers and downloads are off. The guard resolves hostnames
  per request; a DNS-rebinding window between the check and the browser's own lookup remains, so a formal
  deployment must also restrict the sandbox network's egress (STAGE-D-DESIGN-20261202 section 8).
