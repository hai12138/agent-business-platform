"""Static TEST-profile checks only; never starts services or verifies live readiness."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

MAX_PROFILE_BYTES = 32768
RESOURCE_FIELDS = {
    "project", "platform_database", "identity_database", "platform_volume", "identity_volume"
}
PORT_FIELDS = {"web", "api", "identity", "platform_database", "identity_database"}
ORIGIN_FIELDS = {"web", "api", "identity"}
PROFILE_FIELDS = {
    "schema_version", "environment", "bind_address", "resources", "ports", "origins",
    "issuer", "provider_transport", "secret_store",
}
RESERVED_PORTS = {4173, 5173, 5432, 8000, 8080, 8443, 55432, 55433} | set(range(18000, 18100))
GATES = (
    ("trusted_https_certificates", "NOT_VERIFIED"),
    ("isolated_resource_ownership_and_port_availability", "NOT_VERIFIED"),
    ("identity_nomination_and_initialization", "NOT_APPROVED_OR_EXECUTED"),
    ("model_credentials_cr_and_ephemeral_store", "DEVELOPMENT_APPROVED; DEPLOYMENT_NOT_VERIFIED"),
    ("provider_budget_and_data_egress", "NOT_APPROVED"),
    ("real_provider_connection", "NOT_ATTEMPTED"),
)


def _report(valid: bool) -> dict[str, object]:
    return {
        "status": "PREPARED_WITH_GATES" if valid else "INVALID_CONFIGURATION",
        "evidence": "STATIC_CONFIGURATION_ONLY; NO_REAL_TLS_LOGIN_OR_PROVIDER_EVIDENCE",
        "real_calls_allowed": False,
        "gates": [{"gate": name, "status": status} for name, status in GATES],
    }


def _closed(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("closed object required")
    return value


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def _reject_constant(_value: str) -> object:
    raise ValueError("nonstandard JSON")


def _origin(value: object, port: object) -> str:
    if not isinstance(value, str) or len(value) > 2048 or not value.isascii():
        raise ValueError("invalid origin")
    if not value.startswith("https://") or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError("invalid origin")
    parts = urlsplit(value)
    hostname = parts.hostname or ""
    if (
        parts.username is not None or parts.password is not None or parts.path
        or "?" in value or "#" in value or "\\" in value
        or parts.port != port
        or re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", hostname) is None
        or any(len(label) > 63 for label in hostname.split("."))
        or len(hostname) > 253
        or parts.netloc != f"{hostname}:{port}"
    ):
        raise ValueError("invalid origin")
    return value


def validate_profile(text: str) -> dict[str, object]:
    """Validate only supplied JSON text. No DNS, certificates, environment or secrets are read."""
    try:
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_PROFILE_BYTES:
            raise ValueError("profile too large")
        profile = _closed(json.loads(text, object_pairs_hook=_unique_object,
                                     parse_constant=_reject_constant), PROFILE_FIELDS)
        if type(profile["schema_version"]) is not int or profile["schema_version"] != 1:
            raise ValueError("unsupported schema")
        if profile["environment"] != "TEST" or profile["provider_transport"] != "synthetic":
            raise ValueError("synthetic TEST only")
        if profile["bind_address"] not in ("127.0.0.1", "::1"):
            raise ValueError("literal loopback required")
        store = _closed(profile["secret_store"], {"mode", "approval"})
        if store != {"mode": "ephemeral_process", "approval": "DEVELOPMENT_APPROVED"}:
            raise ValueError("deployment remains independently gated")
        resources = _closed(profile["resources"], RESOURCE_FIELDS)
        for label in resources.values():
            if (
                not isinstance(label, str) or len(label) > 63
                or re.fullmatch(r"local_acceptance_[a-z0-9]+(?:_[a-z0-9]+)*", label) is None
            ):
                raise ValueError("dedicated resource names required")
        if len(set(resources.values())) != len(RESOURCE_FIELDS):
            raise ValueError("resource names must be distinct")
        ports = _closed(profile["ports"], PORT_FIELDS)
        for port in ports.values():
            if type(port) is not int or not 1024 <= port <= 65535 or port in RESERVED_PORTS:
                raise ValueError("dedicated ports required")
        if len(set(ports.values())) != len(PORT_FIELDS):
            raise ValueError("ports must be distinct")
        origins = _closed(profile["origins"], ORIGIN_FIELDS)
        for name in ORIGIN_FIELDS:
            _origin(origins[name], ports[name])
        issuer = profile["issuer"]
        prefix = str(origins["identity"]) + "/realms/"
        if (
            not isinstance(issuer, str) or not issuer.startswith(prefix)
            or re.fullmatch(r"local-acceptance-[a-z0-9]+(?:-[a-z0-9]+)*",
                            issuer[len(prefix):]) is None
            or len(issuer[len(prefix):]) > 63
        ):
            raise ValueError("exact dedicated realm issuer required")
    except (ValueError, TypeError, RecursionError):
        return _report(False)
    return _report(True)


def main(argv: list[str] | None = None) -> int:
    """Read one explicit profile; output no input fields, filenames or exception details."""
    arguments = sys.argv[1:] if argv is None else argv
    report = _report(False)
    if len(arguments) == 1:
        try:
            with Path(arguments[0]).open("rb") as source:
                encoded = source.read(MAX_PROFILE_BYTES + 1)
            if len(encoded) <= MAX_PROFILE_BYTES:
                report = validate_profile(encoded.decode("utf-8"))
        except (OSError, ValueError):
            pass
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "PREPARED_WITH_GATES" else 2


if __name__ == "__main__":
    raise SystemExit(main())
