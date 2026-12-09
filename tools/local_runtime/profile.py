"""The private runtime profile (`.local/runtime-profile.json`): every machine path and secret-file
location the local launcher needs. The repository holds only the secret-free template
(infra/local-runtime/runtime-profile.example.json); secret values are never read here."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA = "runtime-profile/1"
DEFAULT_PROFILE = ".local/runtime-profile.json"

TOP_KEYS = {
    "schema",
    "installation_root",
    "candidate_root",
    "state_dir",
    "launch",
    "node",
    "gateway_dir",
    "agent_session_manifest",
    "provider_stages_file",
    "workflow_engine_file",
    "agent",
    "content",
    "connector",
    "account_label_reader_file",
    "identity_admin_file",
    "calendar",
    "pins",
}
LAUNCH_KEYS = {
    "operator_record",
    "certificate",
    "private_key",
    "credential_master_key_file",
    "dsh_artifact_manifest",
}
CONTENT_KEYS = {
    "facts_file",
    "normal_facts_file",
    "ca_bundle",
    "engine_token_file",
    "engine_origin",
    "broker_origin",
}
CONNECTOR_KEYS = {"dir", "api_port", "postgres_port", "postgres_database"}
CALENDAR_KEYS = {"opening_hours_wheel", "candidate_site", "pytz_wheel"}
AGENT_KEYS = {"model_policies", "litellm_policy_resource"}
OPTIONAL_KEYS = {"workers", "rehearsal", "installation"}
CONTAINER_ORIGIN_HOSTS = ("platform",)
# Container installations leave these out: the feature is off (connector specimen, content engine,
# calendar adapter) and the matching startup wiring is skipped. Present keys behave as before.
FEATURE_SECTIONS = {"connector", "content", "calendar"}
OPTIONAL_LAUNCH = frozenset({"operator_record"})
OPTIONAL_AGENT = frozenset({"model_policies", "litellm_policy_resource"})
REHEARSAL_KEYS = {"api_port", "platform_database_port", "api_profile"}
REQUIRED_PINS = ("content.facts_file", "content.normal_facts_file")
PATH_FIELDS = (
    "installation_root",
    "candidate_root",
    "state_dir",
    "node",
    "gateway_dir",
    "agent_session_manifest",
    "provider_stages_file",
    "workflow_engine_file",
    "account_label_reader_file",
    "identity_admin_file",
)
SECRET_FILES = (
    "launch.private_key",
    "launch.credential_master_key_file",
    "content.engine_token_file",
    "connector.dir",
    "workflow_engine_file",
    "identity_admin_file",
    "account_label_reader_file",
)


class ProfileError(ValueError):
    pass


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProfileError(f"duplicate field {key}")
        result[key] = value
    return result


def _section(
    raw: dict[str, Any], name: str, keys: set[str], optional: frozenset[str] = frozenset()
) -> dict[str, Any]:
    value = raw.get(name)
    if not isinstance(value, dict) or not (keys - optional) <= set(value) <= keys:
        raise ProfileError(f"{name} must hold exactly: {', '.join(sorted(keys))}")
    return value


def _absolute(value: Any, where: str) -> Path:
    if not isinstance(value, str) or not value or value.startswith("<") or not os.path.isabs(value):
        raise ProfileError(f"{where} must be an absolute path")
    return Path(value)


def _origin(value: Any, where: str, container: bool = False) -> str:
    """https://localhost:<port>; in a container installation also https://<internal name>:<port>."""
    hosts = ("localhost", *CONTAINER_ORIGIN_HOSTS) if container else ("localhost",)
    if isinstance(value, str):
        for host in hosts:
            prefix = f"https://{host}:"
            if value.startswith(prefix) and value[len(prefix) :].isdigit():
                return value
    raise ProfileError(f"{where} must be https://localhost:<port>" + (" or https://platform:<port>" if container else ""))


def _port(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65535:
        raise ProfileError(f"{where} must be a port number")
    return value


@dataclass(frozen=True)
class RuntimeProfile:
    path: Path
    raw: dict[str, Any]

    def get(self, dotted: str) -> Any:
        value: Any = self.raw
        for part in dotted.split("."):
            value = value[part]
        return value

    def file(self, dotted: str) -> Path:
        return Path(self.get(dotted))

    def optional(self, dotted: str) -> Any:
        """The value, or None when this (optional) key is absent."""
        try:
            return self.get(dotted)
        except (KeyError, TypeError):
            return None

    @property
    def container_installation(self) -> bool:
        return self.raw.get("installation") == "container"

    @property
    def workers_enabled(self) -> bool:
        """False runs the API only: no Gateway, no worker process, no background runtime workers."""
        return bool(self.raw.get("workers", True))

    @property
    def rehearsal(self) -> dict[str, Any] | None:
        value = self.raw.get("rehearsal")
        return dict(value) if value else None

    @property
    def candidate_root(self) -> Path:
        return Path(self.raw["candidate_root"])

    @property
    def installation_root(self) -> Path:
        return Path(self.raw["installation_root"])

    @property
    def state_dir(self) -> Path:
        return Path(self.raw["state_dir"])

    @property
    def pins(self) -> dict[str, str]:
        return dict(self.raw["pins"])

    def verify_pins(self) -> None:
        """Data files named by `pins` must still hash to the recorded value."""
        for dotted, expected in self.raw["pins"].items():
            if hashlib.sha256(self.file(dotted).read_bytes()).hexdigest() != expected:
                raise ProfileError(f"pinned file changed: {dotted}")

    def redacted(self) -> dict[str, Any]:
        """Paths stay (they are what an operator compares); nothing in the profile is a secret value,
        but pins and file contents are never echoed."""
        view = json.loads(json.dumps(self.raw))
        view["pins"] = sorted(view["pins"])
        return view


def parse(raw: dict[str, Any], path: Path = Path("<memory>")) -> RuntimeProfile:
    present = set(raw) - OPTIONAL_KEYS
    if present | FEATURE_SECTIONS != TOP_KEYS | FEATURE_SECTIONS or not TOP_KEYS - FEATURE_SECTIONS <= present:
        missing, extra = sorted(TOP_KEYS - FEATURE_SECTIONS - present), sorted(present - TOP_KEYS)
        raise ProfileError(f"profile fields differ: missing {missing}, unknown {extra}")
    container = raw.get("installation") == "container"
    if "installation" in raw and not container:
        raise ProfileError('installation must be "container" when present')
    if "workers" in raw and not isinstance(raw["workers"], bool):
        raise ProfileError("workers must be true or false")
    if "rehearsal" in raw:
        rehearsal = _section(raw, "rehearsal", REHEARSAL_KEYS)
        _port(rehearsal["api_port"], "rehearsal.api_port")
        _port(rehearsal["platform_database_port"], "rehearsal.platform_database_port")
        _absolute(rehearsal["api_profile"], "rehearsal.api_profile")
    if raw["schema"] != SCHEMA:
        raise ProfileError("unknown profile schema")
    for name in PATH_FIELDS:
        _absolute(raw[name], name)
    launch = _section(raw, "launch", LAUNCH_KEYS, OPTIONAL_LAUNCH)
    for name, value in launch.items():
        _absolute(value, "launch." + name)
    if "content" in raw:
        content = _section(raw, "content", CONTENT_KEYS)
        for name in ("facts_file", "normal_facts_file", "ca_bundle", "engine_token_file"):
            _absolute(content[name], "content." + name)
        _origin(content["engine_origin"], "content.engine_origin", container)
        _origin(content["broker_origin"], "content.broker_origin", container)
    if "connector" in raw:
        connector = _section(raw, "connector", CONNECTOR_KEYS)
        _absolute(connector["dir"], "connector.dir")
        _port(connector["api_port"], "connector.api_port")
        _port(connector["postgres_port"], "connector.postgres_port")
        if (
            not isinstance(connector["postgres_database"], str)
            or not connector["postgres_database"]
        ):
            raise ProfileError("connector.postgres_database is required")
    if "calendar" in raw:
        for name, value in _section(raw, "calendar", CALENDAR_KEYS).items():
            _absolute(value, "calendar." + name)
    agent = _section(raw, "agent", AGENT_KEYS, OPTIONAL_AGENT)
    policies = agent.get("model_policies", [["x", "y"]])
    if "model_policies" in agent and (
        not isinstance(policies, list)
        or not all(
            isinstance(item, list)
            and len(item) == 2
            and all(isinstance(part, str) and part for part in item)
            for item in policies
        )
    ):
        raise ProfileError("agent.model_policies must list [resource id, version] pairs")
    if "litellm_policy_resource" in agent and (
        not isinstance(agent["litellm_policy_resource"], str)
        or not agent["litellm_policy_resource"]
    ):
        raise ProfileError("agent.litellm_policy_resource is required")
    pins = raw["pins"]
    if not isinstance(pins, dict):
        raise ProfileError("pins must be an object")
    for dotted, digest in pins.items():
        try:
            RuntimeProfile(path, raw).get(dotted)
        except (KeyError, TypeError):
            raise ProfileError(f"pin names an unknown field: {dotted}") from None
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise ProfileError(f"pin is not a sha256: {dotted}")
    for dotted in REQUIRED_PINS if "content" in raw else ():
        if dotted not in pins:
            raise ProfileError(f"pin required: {dotted}")
    return RuntimeProfile(path, raw)


def load(path: Path) -> RuntimeProfile:
    """Reads the profile; it must be an owner-only regular file (it names secret-file locations)."""
    info = os.lstat(path)
    if (
        not stat.S_ISREG(info.st_mode)
        or stat.S_IMODE(info.st_mode) & 0o077
        or info.st_uid != os.getuid()
    ):
        raise ProfileError("the runtime profile must be an owner-only (0600) regular file")
    raw: Any = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(raw, dict):
        raise ProfileError("the runtime profile must be an object")
    return parse(raw, path)
