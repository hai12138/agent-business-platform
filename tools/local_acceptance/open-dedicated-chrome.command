#!/bin/zsh
set -eu
local_root="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$local_root"
print 'Opens an isolated Chrome profile with sync disabled. Import only the public CA, not a private key. Do not use the macOS certificate-management link.'
print "Public CA: $local_root/.local/local-acceptance-tls/local_acceptance_manual/ca.pem"
exec "$local_root/apps/api/.venv/bin/python" -I "$local_root/tools/arm64_dev.py" local-acceptance-chrome --open-by-human
