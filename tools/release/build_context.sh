#!/bin/sh
# Assembles the docker build contexts (platform: <out>, web: <out>/../webctx) from the committed tree plus the
# committed prebuilt DSH/gateway artifacts under infra/deploy/artifacts and the pinned calendar wheels (PyPI).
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
# Prebuilt DSH / gateway artifacts are committed under infra/deploy/artifacts (git archive: the committed bytes);
# the calendar wheels come from PyPI (cached under .local/build-cache, or $ABP_WHEEL_DIR offline).
# Every file must match infra/deploy/artifacts.lock.json or the context is not made.
mkdir -p "$OUT/artifacts/calendar"
git archive HEAD infra/deploy/artifacts | tar -x -C "$OUT/src"
for d in gateway agent-session model-host; do cp -R "$OUT/src/infra/deploy/artifacts/$d" "$OUT/artifacts/$d"; done
rm -rf "$OUT/src/infra/deploy/artifacts"
python3 "$ROOT/tools/release/fetch_wheels.py" "$OUT/artifacts/calendar" >/dev/null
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
# The whole gateway directory against its own contents manifest (every listed file present and equal).
listed = json.load(open(out + "/artifacts/gateway/contents.sha256.json"))
for name, digest in listed.items():
    path = f"{out}/artifacts/gateway/{name}"
    try:
        actual = hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        sys.exit(f"gateway artifact file missing: {name}")
    if actual != digest:
        sys.exit(f"gateway artifact file differs from contents.sha256.json: {name}")
print("artifacts match artifacts.lock.json; gateway contents match contents.sha256.json")
PY
# web context (committed sources only)
WEB="$OUT/../webctx"; rm -rf "$WEB"; mkdir -p "$WEB"
git archive HEAD package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web | tar -x -C "$WEB"
cp "$ROOT/infra/deploy/Caddyfile" "$ROOT/infra/deploy/edge-entrypoint.sh" "$WEB/"
echo "context ready: $OUT $WEB"
