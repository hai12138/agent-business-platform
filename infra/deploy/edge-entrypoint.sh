#!/bin/sh
# Writes the deployment config the web reads (window.__ABP_CONFIG__) and starts Caddy.
set -eu
: "${ABP_PUBLIC_BASE_URL:?}"
REALM="${ABP_REALM:-abp}"
CLIENT="${ABP_WEB_CLIENT_ID:-abp-web}"
TRANSPORT_LINE=""
[ "${ABP_TLS_MODE:-file}" != none ] || TRANSPORT_LINE=',
  transport: "http"'
cat > /srv/config.js <<JS
window.__ABP_CONFIG__ = {
  issuer: "${ABP_PUBLIC_BASE_URL}/auth/realms/${REALM}",
  clientId: "${CLIENT}",
  dataMode: "api"${TRANSPORT_LINE}
};
JS
MODE="${ABP_TLS_MODE:-file}"
SITE="${ABP_SITE_ADDRESS:-localhost}"
case "$MODE" in
  file)
    [ -r /etc/abp/tls/cert.pem ] && [ -r /etc/abp/tls/key.pem ] || { echo "ABP_TLS_MODE=file needs /etc/abp/tls/cert.pem and key.pem" >&2; exit 1; }
    GLOBAL="	auto_https disable_redirects
	default_sni ${SITE}"
    TLS="tls /etc/abp/tls/cert.pem /etc/abp/tls/key.pem" ;;
  acme)
    : "${ABP_ACME_EMAIL:?ABP_TLS_MODE=acme needs ABP_ACME_EMAIL}"
    case "$SITE" in localhost|*:*|"") echo "ABP_TLS_MODE=acme needs a public ABP_SITE_ADDRESS (DNS name)" >&2; exit 1 ;; esac
    GLOBAL="	email ${ABP_ACME_EMAIL}
	default_sni ${SITE}"
    TLS="" ;;
  internal)
    GLOBAL="	auto_https disable_redirects
	default_sni ${SITE}"
    TLS="tls internal" ;;
  none)
    # Plain HTTP only (private installations without certificates): the site is the exact HTTP address.
    GLOBAL="	auto_https off"
    SITE="http://${SITE}"
    TLS="" ;;
  *) echo "ABP_TLS_MODE must be file, acme, internal or none" >&2; exit 1 ;;
esac
# Behind a reverse proxy (Nginx...) on this host or LAN: honour its X-Forwarded-* headers.
if [ "${ABP_BEHIND_PROXY:-}" = 1 ]; then
  GLOBAL="$GLOBAL
	servers {
		trusted_proxies static private_ranges
	}"
fi
export GLOBAL SITE TLS
awk '{ if ($0 == "@@GLOBAL@@") print ENVIRON["GLOBAL"]; else { gsub(/@@SITE@@/, ENVIRON["SITE"]); gsub(/@@TLS@@/, ENVIRON["TLS"]); print } }' /etc/caddy/Caddyfile.tmpl > /tmp/Caddyfile
exec caddy run --config /tmp/Caddyfile --adapter caddyfile
