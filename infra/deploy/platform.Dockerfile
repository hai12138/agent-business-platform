# abp-platform. Build context: the context made by tools/release/build_context.sh.
# Base images are pinned by multi-arch index digest.
FROM docker.io/library/node:24.13.0-bookworm-slim@sha256:4660b1ca8b28d6d1906fd644abe34b2ed81d15434d26d845ef0aced307cf4b6f AS node

FROM docker.io/library/python:3.12.7-slim-bookworm@sha256:60d9996b6a8a3689d36db740b49f4327be3be09a21122bd02fb8895abb38b50d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --require-hashes --no-deps -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY --from=node /usr/local/bin/node /usr/local/bin/node
RUN groupadd --gid 10001 abp && useradd --uid 10001 --gid abp --home-dir /opt/abp --create-home abp
WORKDIR /opt/abp
COPY src/apps/api/agent_platform_api /opt/abp/app/agent_platform_api
COPY src/services/workflow-adapter /opt/abp/app/services/workflow-adapter
COPY src/tools /opt/abp/app/tools
COPY src/migrations /opt/abp/app/migrations
COPY src/infra /opt/abp/app/infra
COPY src/contracts /opt/abp/app/contracts
# D0 only: verified artifacts copied from the local installation (D1 gap: reproducible builds, sha256 in artifacts.sha256)
COPY artifacts /opt/abp/artifacts
COPY artifacts.sha256 /opt/abp/artifacts.sha256
RUN mkdir -p /var/lib/abp/state /var/lib/abp/install /run/abp/secrets /run/abp/tls \
 && chmod 700 /run/abp/secrets && chown -R abp:abp /var/lib/abp /run/abp /opt/abp
ENV PYTHONPATH=/opt/abp/app:/opt/abp/app/services/workflow-adapter
USER abp
EXPOSE 19444
CMD ["python", "-I", "-B", "/opt/abp/app/tools/deploy/serve_container.py", "candidate", "--profile", "/run/abp/secrets/runtime-profile.json"]
