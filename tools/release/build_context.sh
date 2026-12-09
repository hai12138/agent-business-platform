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
PACKAGED="apps/api/agent_platform_api apps/api/pyproject.toml apps/api/uv.lock services/workflow-adapter services/dsh-gateway/model-validation tools/local_runtime tools/local_acceptance tools/deploy migrations infra/local-acceptance infra/deploy contracts package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web"
if [ -n "$(git status --porcelain --untracked-files=no -- $PACKAGED)" ]; then
  echo "refusing: uncommitted changes in packaged paths" >&2; git status --short -- $PACKAGED >&2; exit 1
fi
git archive HEAD apps/api/agent_platform_api apps/api/pyproject.toml apps/api/uv.lock services/workflow-adapter services/dsh-gateway/model-validation \
  tools/local_runtime tools/local_acceptance tools/deploy migrations infra/local-acceptance infra/deploy/release-images.lock.json contracts \
  | tar -x -C "$OUT/src"
# Hash-pinned requirements from the lock (no dev group)
(cd apps/api && uv export --frozen --no-dev --no-emit-project --format requirements-txt) > "$OUT/requirements.txt"
# Verified DSH / calendar artifacts from the local installation (a D1 gap until they are built reproducibly);
# every file must match infra/deploy/artifacts.lock.json or the context is not made.
LOCAL="${ABP_LOCAL:-$ROOT/.local}"
mkdir -p "$OUT/artifacts/agent-session" "$OUT/artifacts/model-host" "$OUT/artifacts/calendar"
cp -R "$LOCAL/s5-forwarding-review-fixed-install" "$OUT/artifacts/gateway"
S="$LOCAL/local-system-completion-20261104/l08/step7z-20261118/r4-artifact/artifact"
cp "$S/agent-host.mjs" "$S/deny-network.sb" "$OUT/artifacts/agent-session/"
cp "$LOCAL/core-chain-20261015/dsh/model-host.mjs" "$OUT/artifacts/model-host/"
cp "$LOCAL/s6-opening-linux-20261008/"opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_*.whl \
   "$LOCAL/s6-opening-linux-20261008/pytz-2026.5-py2.py3-none-any.whl" "$OUT/artifacts/calendar/"
cp "$ROOT/infra/deploy/artifacts.lock.json" "$OUT/artifacts.lock.json"
python3 - "$OUT" <<'PY'
import hashlib, json, sys
out = sys.argv[1]
mapping = {
    "agent-host": "artifacts/agent-session/agent-host.mjs",
    "agent-session-profile": "artifacts/agent-session/deny-network.sb",
    "model-host": "artifacts/model-host/model-host.mjs",
    "gateway": "artifacts/gateway/gateway.mjs",
    "opening-hours-aarch64": "artifacts/calendar/opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
    "opening-hours-x86_64": "artifacts/calendar/opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "pytz": "artifacts/calendar/pytz-2026.5-py2.py3-none-any.whl",
    "host-runner": "src/services/dsh-gateway/model-validation/host-runner.mjs",
    "model-validation-profile": "src/services/dsh-gateway/model-validation/deny-network.sb",
    "canonical-hash": "src/services/dsh-gateway/model-validation/canonical_hash.py",
}
lock = {e["name"]: e for e in json.load(open(out + "/artifacts.lock.json"))["artifacts"]}
for name, rel in mapping.items():
    actual = hashlib.sha256(open(f"{out}/{rel}", "rb").read()).hexdigest()
    if actual != lock[name]["sha256"]:
        sys.exit(f"artifact differs from artifacts.lock.json: {name}")
print("artifacts match artifacts.lock.json")
PY
# web context (committed sources only)
WEB="$OUT/../webctx"; rm -rf "$WEB"; mkdir -p "$WEB"
git archive HEAD package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web | tar -x -C "$WEB"
cp "$ROOT/infra/deploy/Caddyfile" "$ROOT/infra/deploy/edge-entrypoint.sh" "$WEB/"
echo "context ready: $OUT $WEB"
