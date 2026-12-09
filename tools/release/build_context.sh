#!/bin/sh
# Assembles the docker build contexts (platform: <out>, web: <out>/../webctx) from the committed tree plus the
# verified DSH/gateway artifacts of the local installation (until they are built reproducibly).
# Refuses to run when a packaged path has uncommitted changes.
# Usage: tools/release/build_context.sh <output-dir>
set -eu
OUT="${1:?output dir}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
rm -rf "$OUT"; mkdir -p "$OUT/src" "$OUT/artifacts"
cd "$ROOT"
PACKAGED="apps/api/agent_platform_api apps/api/pyproject.toml apps/api/uv.lock services/workflow-adapter tools/local_runtime tools/local_acceptance tools/deploy migrations infra/local-acceptance infra/deploy contracts package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web"
if [ -n "$(git status --porcelain --untracked-files=all -- $PACKAGED)" ]; then
  echo "refusing: uncommitted changes in packaged paths" >&2; git status --short -- $PACKAGED >&2; exit 1
fi
git archive HEAD apps/api/agent_platform_api apps/api/pyproject.toml apps/api/uv.lock services/workflow-adapter \
  tools/local_runtime tools/local_acceptance tools/deploy migrations infra/local-acceptance contracts \
  | tar -x -C "$OUT/src"
# Hash-pinned requirements from the lock (no dev group)
(cd apps/api && uv export --frozen --no-dev --no-emit-project --format requirements-txt) > "$OUT/requirements.txt"
# D0 only: verified artifacts copied from the local installation (a D1 gap: build them reproducibly)
LOCAL="$ROOT/.local"
cp -R "$LOCAL/s5-forwarding-review-fixed-install" "$OUT/artifacts/gateway"
mkdir -p "$OUT/artifacts/agent-session"
S="$LOCAL/local-system-completion-20261104/l08/step7z-20261118/r4-artifact/artifact"
cp "$S/agent-host.mjs" "$S/deny-network.sb" "$OUT/artifacts/agent-session/"
( cd "$OUT" && find artifacts -type f -exec shasum -a 256 {} + | sort -k2 > artifacts.sha256 )
# web context (committed sources only)
WEB="$OUT/../webctx"; rm -rf "$WEB"; mkdir -p "$WEB"
git archive HEAD package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web | tar -x -C "$WEB"
cp "$ROOT/infra/deploy/Caddyfile" "$ROOT/infra/deploy/edge-entrypoint.sh" "$WEB/"
echo "context ready: $OUT $WEB"
