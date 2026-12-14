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
COPY --chown=abp:abp src/apps/api/agent_platform_api /opt/abp/app/agent_platform_api
COPY --chown=abp:abp src/services/workflow-adapter /opt/abp/app/services/workflow-adapter
COPY --chown=abp:abp src/services/dsh-gateway/model-validation /opt/abp/app/services/dsh-gateway/model-validation
COPY --chown=abp:abp src/tools /opt/abp/app/tools
COPY --chown=abp:abp src/migrations /opt/abp/app/migrations
COPY --chown=abp:abp src/infra /opt/abp/app/infra
COPY --chown=abp:abp src/contracts /opt/abp/app/contracts
# DSH / gateway / calendar artifacts: verified against artifacts.lock.json by tools/release/build_context.sh
COPY --chown=abp:abp artifacts/gateway /opt/abp/artifacts/gateway
COPY --chown=abp:abp artifacts/agent-session /opt/abp/artifacts/agent-session
COPY --chown=abp:abp artifacts/model-host /opt/abp/artifacts/model-host
COPY --chown=abp:abp artifacts/calendar /opt/abp/calendar
COPY --chown=abp:abp artifacts.lock.json /opt/abp/artifacts.lock.json
ARG TARGETARCH
RUN python - <<'PY'
import os, zipfile, pathlib
arch = "aarch64.manylinux2014_aarch64" if os.environ["TARGETARCH"] == "arm64" else "x86_64.manylinux2014_x86_64"
wheel = next(pathlib.Path("/opt/abp/calendar").glob("opening_hours_py-*manylinux_2_17_" + arch + ".whl"))
with zipfile.ZipFile(wheel) as archive:
    for name in archive.namelist():
        if name.startswith("opening_hours/") and not name.endswith("/"):
            target = pathlib.Path("/opt/abp/calendar/site") / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(name))
            for part in (target, *target.parents):
                if part == pathlib.Path("/opt/abp/calendar"):
                    break
                os.chown(part, 10001, 10001)
PY
RUN install -m 0755 /opt/abp/app/tools/deploy/sandbox_exec.py /usr/local/bin/abp-sandbox-exec
RUN mkdir -p /var/lib/abp/state /var/lib/abp/install /var/lib/abp/work /run/abp/secrets /run/abp/tls /run/abp-sandbox \
 && chmod 700 /run/abp/secrets && chown -R abp:abp /var/lib/abp /run/abp /run/abp-sandbox
ENV PYTHONPATH=/opt/abp/app:/opt/abp/app/services/workflow-adapter LITELLM_LOCAL_MODEL_COST_MAP=True
USER abp
EXPOSE 19444
CMD ["python", "-I", "-B", "/opt/abp/app/tools/deploy/serve_container.py", "candidate", "--profile", "/run/abp/secrets/runtime-profile.json"]
