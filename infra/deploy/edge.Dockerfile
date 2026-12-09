# abp-edge: static web build + Caddy. Build context: the web context made by tools/release/build_context.sh.
# The OIDC issuer / client id / data mode come from /config.js written at container start (ABP_* env); the
# VITE_* build values are only the fallback.
FROM docker.io/library/node:24.13.0-bookworm-slim@sha256:4660b1ca8b28d6d1906fd644abe34b2ed81d15434d26d845ef0aced307cf4b6f AS web
ENV VITE_DATA_MODE=api VITE_API_BASE_URL=/api
WORKDIR /w
RUN corepack enable && corepack prepare pnpm@10.28.2 --activate
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN pnpm install --frozen-lockfile
COPY apps/web apps/web
RUN pnpm --dir apps/web exec vite build

FROM docker.io/library/caddy:2.11.8@sha256:4fcafa98afd1c2e642e353e3c5cf9ddbe892fcee14bc990e7ba2c5b78e51f9cf
COPY --from=web /w/apps/web/dist /srv
COPY Caddyfile /etc/caddy/Caddyfile.tmpl
COPY --chmod=0755 edge-entrypoint.sh /usr/local/bin/edge-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/edge-entrypoint.sh"]
