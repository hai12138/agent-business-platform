"""One-shot preparation of a container installation's private files (idempotent).

Writes, when absent: the internal CA + `platform` server certificate (tls dir), the model credential
master key, the Flowable connection file and the container runtime profile (secrets dir, 0700/0600).
Environment: ABP_SECRETS_DIR (/run/abp/secrets), ABP_TLS_DIR (/run/abp/tls), ABP_STATE_DIR
(/var/lib/abp/state), FLOWABLE_BASE_URL, FLOWABLE_USER, FLOWABLE_PASSWORD, ABP_WORKERS (false)."""

from __future__ import annotations

import base64
import json
import os
import platform
import secrets
import sys
from pathlib import Path
from uuid import uuid4

from agent_platform_api.browser import site_key
from agent_platform_api.integrations import source_key
from agent_platform_api.visitor import cookie as visitor_cookie

from tools.deploy import internal_ca

APP = Path("/opt/abp/app")
ARTIFACTS = Path("/opt/abp/artifacts")
CALENDAR = Path("/opt/abp/calendar")
LOCK = Path("/opt/abp/artifacts.lock.json")
WORK = Path("/var/lib/abp/work")


def artifact_lock() -> dict[str, dict[str, str]]:
    return {entry["name"]: entry for entry in json.loads(LOCK.read_text())["artifacts"]}


def _private_json(path: Path, value: dict[str, object]) -> None:
    if path.exists():
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(value, handle)


def mark_container(path: Path) -> None:
    """Profiles written before the flag existed learn it on the next preparation (idempotent)."""
    value = json.loads(path.read_text())
    if value.get("installation") == "container":
        return
    value["installation"] = "container"
    temporary = path.with_suffix(".new")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(value, handle)
    os.replace(temporary, path)


def profile(
    secrets_dir: Path, tls_dir: Path, state_dir: Path, workers: bool
) -> dict[str, object]:
    lock = artifact_lock()
    arch = "aarch64" if platform.machine() in ("aarch64", "arm64") else "x86_64"
    return {
        "schema": "runtime-profile/1",
        "installation": "container",
        "installation_root": "/var/lib/abp/install",
        "candidate_root": str(APP),
        "state_dir": str(state_dir),
        "launch": {
            "certificate": str(tls_dir / "server.pem"),
            "private_key": str(tls_dir / "server-key.pem"),
            "credential_master_key_file": str(
                secrets_dir / "model-credentials.key.json"
            ),
            "dsh_artifact_manifest": str(secrets_dir / "dsh-artifact-manifest.json"),
        },
        "node": lock["node"]["path"],
        "gateway_dir": str(Path(lock["gateway"]["path"]).parent),
        "agent_session_manifest": str(secrets_dir / "agent-session-manifest.json"),
        "provider_stages_file": str(state_dir / "provider-stages.jsonl"),
        "workflow_engine_file": str(secrets_dir / "workflow-engine.json"),
        "account_label_reader_file": str(secrets_dir / "account-label-reader.json"),
        "identity_admin_file": str(secrets_dir / "identity-admin.json"),
        "calendar": {
            "opening_hours_wheel": lock["opening-hours-" + arch]["path"],
            "candidate_site": str(CALENDAR / "site"),
            "pytz_wheel": lock["pytz"]["path"],
        },
        "agent": {},
        "pins": {},
        "workers": workers,
    }


def dsh_manifests(secrets_dir: Path) -> None:
    """The two DSH manifests, derived from the committed artifacts lock (paths in the image + sha256)."""
    lock = artifact_lock()
    _private_json(
        secrets_dir / "agent-session-manifest.json",
        {
            "format": "platform-dsh-agent-session-artifact/1",
            "dsh_commit": json.loads(LOCK.read_text())["dsh_commit"],
            "node": lock["node"]["path"],
            "bundle": lock["agent-host"]["path"],
            "bundle_sha256": lock["agent-host"]["sha256"],
            "profile": lock["agent-session-profile"]["path"],
            "profile_sha256": lock["agent-session-profile"]["sha256"],
        },
    )
    _private_json(
        secrets_dir / "dsh-artifact-manifest.json",
        {
            "node": lock["node"]["path"],
            "runner": lock["host-runner"]["path"],
            "bundle": lock["model-host"]["path"],
            "bundle_sha256": lock["model-host"]["sha256"],
            "python": lock["python"]["path"],
            "index_root": str(WORK / "index"),
        },
    )


def ensure_source_key(secrets_dir: Path) -> Path:
    """The data source credential master key; created once, never overwritten."""
    path = secrets_dir / "source-credentials.key"
    if not path.exists():
        source_key.create(path)
    return path


def prepare(env: dict[str, str]) -> None:
    secrets_dir = Path(env.get("ABP_SECRETS_DIR", "/run/abp/secrets"))
    tls_dir = Path(env.get("ABP_TLS_DIR", "/run/abp/tls"))
    state_dir = Path(env.get("ABP_STATE_DIR", "/var/lib/abp/state"))
    secrets_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(secrets_dir, 0o700)
    state_dir.mkdir(parents=True, exist_ok=True)
    Path("/var/lib/abp/install").mkdir(parents=True, exist_ok=True)
    internal_ca.generate(tls_dir)
    bundle = tls_dir / "ca-bundle.pem"
    if not bundle.exists():
        # System roots plus the internal CA: the platform's own TLS self-check and any client of
        # `https://platform` trust it without losing the public roots (SSL_CERT_FILE points here).
        system = Path("/etc/ssl/certs/ca-certificates.crt")
        roots = system.read_bytes() if system.exists() else b""
        bundle.write_bytes(roots + b"\n" + (tls_dir / "ca.pem").read_bytes())
    _private_json(
        secrets_dir / "model-credentials.key.json",
        {
            "schema_version": "model-master-key/1",
            "key_id": str(uuid4()),
            "key": base64.b64encode(secrets.token_bytes(32)).decode(),
        },
    )
    _private_json(
        secrets_dir / "workflow-engine.json",
        {
            "schema_version": "workflow-engine/1",
            "base_url": env["FLOWABLE_BASE_URL"],
            "username": env["FLOWABLE_USER"],
            "password": env["FLOWABLE_PASSWORD"],
        },
    )
    dsh_manifests(secrets_dir)
    visitor_key_file = secrets_dir / "visitor-cookie.key"
    if not visitor_key_file.exists():
        visitor_cookie.generate_key_file(visitor_key_file)
    site_key_file = secrets_dir / "site-credentials.key"
    if not site_key_file.exists():
        site_key.create(site_key_file)
    ensure_source_key(secrets_dir)
    workers = env.get("ABP_WORKERS", "false").lower() == "true"
    _private_json(
        secrets_dir / "runtime-profile.json",
        profile(secrets_dir, tls_dir, state_dir, workers),
    )
    mark_container(secrets_dir / "runtime-profile.json")


def main() -> int:
    try:
        prepare(dict(os.environ))
    except Exception as error:  # noqa: BLE001 -- finite diagnostic, no secrets
        print(
            f"prepare_container failed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    print("container files ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
