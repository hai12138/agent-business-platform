#!/bin/sh
# One command to build the offline bundles; the logic is in build.py (works the same on Windows).
#   tools/release/build.sh full  <version> [--arch amd64|arm64|all] [--out DIR]
#   tools/release/build.sh patch <version> --base <full bundle.tar> [--arch amd64|arm64] [--out DIR]
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$HERE/build.py" "$@"
