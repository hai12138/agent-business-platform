#!/bin/sh
# Writes the deployment config the web reads (window.__ABP_CONFIG__) and starts Caddy.
set -eu
: "${ABP_PUBLIC_BASE_URL:?}"
REALM="${ABP_REALM:-abp}"
CLIENT="${ABP_WEB_CLIENT_ID:-abp-web}"
cat > /srv/config.js <<JS
window.__ABP_CONFIG__ = {
  issuer: "${ABP_PUBLIC_BASE_URL}/auth/realms/${REALM}",
  clientId: "${CLIENT}",
  dataMode: "api"
};
JS
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
