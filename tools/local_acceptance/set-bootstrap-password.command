#!/bin/zsh
set -eu
local_root="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$local_root"
print 'Set only local-bootstrap: enter twice, without echo. Saves a plaintext local 0600 file for service initialization. Does not start services.'
exec "$local_root/apps/api/.venv/bin/python" -I "$local_root/tools/arm64_dev.py" local-acceptance-password --profile infra/local-acceptance/profile.example.json --operator-record .local/local-acceptance-operations/start_isolated_local_services.json
