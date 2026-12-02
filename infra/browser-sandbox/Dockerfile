# Derived from the pinned official Playwright image (browsers included, no npm package inside):
# installs exactly playwright@1.65.2 from the committed lockfile (npm ci, integrity-checked).
FROM mcr.microsoft.com/playwright:v1.65.2-noble@sha256:d25b33f3d4d72b7cdc149823ebe8ced8df5d9cd2ceb543cfc92e1bfac071d2e5
WORKDIR /opt/sandbox
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund && npm cache clean --force
USER pwuser
EXPOSE 3000
ENTRYPOINT ["/opt/sandbox/node_modules/.bin/playwright", "run-server", "--host", "0.0.0.0", "--port", "3000"]
