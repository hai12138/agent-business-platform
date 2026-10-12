"""Offline metadata/reference checks only; no Docker, environment, network or installation."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = {"linux/amd64", "linux/arm64"}
ALIASES = {
    "linux-x64": "linux/amd64",
    "linux-arm64": "linux/arm64",
    "linux/arm64/v8": "linux/arm64",
}
HEX = re.compile(r"[0-9a-f]{64}")
LABEL = re.compile(r"[a-z][a-z0-9_.-]{0,79}")
IMAGE = re.compile(r"[a-z0-9][A-Za-z0-9._:/-]*@sha256:[0-9a-f]{64}")


def platform(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    result = ALIASES.get(value, value)
    return result if result in PLATFORMS else None


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("metadata_invalid")
        value[key] = item
    return value


def read_json(path: Path) -> Any:
    if (
        path.suffix != ".json"
        or path.is_symlink()
        or any(p.startswith(".env") for p in path.parts)
    ):
        raise ValueError("public_json_required")
    if path.stat().st_size > 512 * 1024:
        raise ValueError("metadata_too_large")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def pinned_image(value: object) -> bool:
    return (
        isinstance(value, str)
        and IMAGE.fullmatch(value) is not None
        and ":latest@" not in value
        and "://" not in value
    )


def exact_version(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value == value.strip()
        and value.lower() not in {"latest", "current", "main", "master", "head"}
        and not any(c in value for c in "^~*<>${}")
    )


def check_bundle(value: Any) -> dict[str, Any]:
    """Check a public projection, not secret-bearing `docker compose config` output."""
    issues: list[dict[str, str]] = []
    facts: dict[str, str] = {}

    def issue(
        code: str, hint: str, component: str = "bundle", severity: str = "error"
    ) -> None:
        issues.append(
            {"code": code, "component": component, "severity": severity, "hint": hint}
        )

    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "target_platform", "services", "artifacts"}
        or type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or platform(value["target_platform"]) is None
        or not isinstance(value["services"], dict)
        or not value["services"]
        or not isinstance(value["artifacts"], list)
    ):
        issue(
            "BUNDLE_INPUT_INVALID",
            "Use only the documented public metadata fields; omit env/secrets.",
        )
        return {"status": "FAIL", "issues": issues, "facts": facts, "static_only": True}
    target = platform(value["target_platform"])
    artifacts: dict[str, dict[str, Any]] = {}
    for row in value["artifacts"]:
        if (
            not isinstance(row, dict)
            or set(row)
            != {"kind", "reference", "version", "platform", "file", "sha256"}
            or not isinstance(row["kind"], str)
            or row["kind"] not in {"image", "gateway"}
            or not isinstance(row["reference"], str)
        ):
            issue(
                "ARTIFACT_INPUT_INVALID",
                "Supply image/gateway identity, version, platform, file and sha256.",
            )
            continue
        reference = row["reference"]
        if reference in artifacts:
            issue(
                "ARTIFACT_DUPLICATE",
                "Keep one unambiguous metadata row per artifact reference.",
            )
        artifacts[reference] = row
        if row["kind"] == "image" and not pinned_image(reference):
            issue(
                "IMAGE_UNPINNED",
                "Use the reviewed immutable @sha256 reference; no mutable/latest pin.",
            )
        if not exact_version(row["version"]):
            issue(
                "ARTIFACT_VERSION_UNPINNED",
                "Record the existing reviewed exact version, not an invented pin.",
            )
        if not isinstance(row["sha256"], str) or HEX.fullmatch(row["sha256"]) is None:
            issue(
                "ARCHIVE_CHECKSUM_MISSING",
                "Record the measured archive SHA-256 separately from its OCI digest.",
            )
        file = row["file"]
        if (
            not isinstance(file, str)
            or not file
            or file == "."
            or PurePosixPath(file).is_absolute()
            or ".." in PurePosixPath(file).parts
            or "\\" in file
            or ":" in file
            or str(PurePosixPath(file)) != file
            or file.endswith("/")
        ):
            issue(
                "ARCHIVE_PATH_INVALID",
                "Use a relative archive member path without traversal.",
            )
        if platform(row["platform"]) is None:
            issue(
                "ARCHITECTURE_UNKNOWN",
                "Obtain artifact platform evidence; static consistency does not prove remote support.",
                severity="warning",
            )
    used: set[str] = set()
    services = value["services"]
    for name, row in services.items():
        if (
            not isinstance(name, str)
            or LABEL.fullmatch(name) is None
            or not isinstance(row, dict)
            or not {"image", "platform", "depends_on"} <= set(row)
            or set(row)
            - {"image", "platform", "depends_on", "emulation", "runtime_artifacts"}
            or not isinstance(row["image"], str)
            or not isinstance(row["depends_on"], list)
            or type(row.get("emulation", False)) is not bool
            or not isinstance(row.get("runtime_artifacts", []), list)
        ):
            issue(
                "SERVICE_INPUT_INVALID",
                "Provide only image/platform/depends_on and optional explicit emulation/runtime_artifacts.",
            )
            continue
        declared = platform(row["platform"])
        if declared is None:
            facts[name] = "unknown"
            issue(
                "ARCHITECTURE_UNKNOWN",
                "Declare the actual service runtime platform; do not assume the host or registry index.",
                name,
                "warning",
            )
        elif declared != target:
            facts[name] = (
                "explicit_emulation" if row.get("emulation") else "wrong_platform"
            )
            if row.get("emulation"):
                issue(
                    "EMULATION_NOT_QUALIFIED",
                    "Explicit foreign-platform execution still needs its own runtime qualification; it is not native support.",
                    name,
                    "warning",
                )
            else:
                issue(
                    "TARGET_PLATFORM_MISMATCH",
                    "Use the reviewed target artifact, or declare/qualify explicit emulation; never relabel an x64 payload.",
                    name,
                )
        else:
            facts[name] = "declared_native_not_verified"
        for dependency in row["depends_on"]:
            if not isinstance(dependency, str) or dependency not in services:
                issue(
                    "COMPOSE_DEPENDENCY_MISSING",
                    "Include the dependency declared by this Compose profile; do not infer additional V1 services.",
                    name,
                )
        references = [row["image"], *row.get("runtime_artifacts", [])]
        if not pinned_image(row["image"]):
            issue(
                "IMAGE_UNPINNED",
                "The Compose image itself must use its reviewed immutable digest.",
                name,
            )
        for index, reference in enumerate(references):
            if not isinstance(reference, str):
                issue(
                    "SERVICE_INPUT_INVALID",
                    "Runtime artifact references must identify existing manifest rows.",
                    name,
                )
                continue
            used.add(reference)
            artifact = artifacts.get(reference)
            if artifact is None:
                issue(
                    "OFFLINE_ARTIFACT_MISSING",
                    "Include the exact referenced image/runtime artifact in the offline metadata inventory.",
                    name,
                )
            elif index == 0 and artifact["kind"] != "image":
                issue(
                    "COMPOSE_IMAGE_KIND_MISMATCH",
                    "A gateway ZIP cannot substitute for a Compose image.",
                    name,
                )
            elif platform(artifact["platform"]) is None:
                facts[name] = "unknown_artifact_architecture"
            elif (
                declared is not None
                and platform(artifact["platform"]) is not None
                and platform(artifact["platform"]) != declared
            ):
                issue(
                    "ARTIFACT_PLATFORM_MISMATCH",
                    "Match artifact platform with actual service platform, including any declared emulation.",
                    name,
                )
    if set(artifacts) - used:
        issue(
            "OFFLINE_ARTIFACT_UNUSED",
            "Remove unused artifacts or declare their intended profile; extra bytes do not establish a dependency.",
            severity="warning",
        )
    issue(
        "ARCHIVE_AND_RUNTIME_NOT_VERIFIED",
        "This check reads metadata only, not archive bytes, remote manifests, native runtime or release gates.",
        severity="warning",
    )
    return {
        "status": "FAIL"
        if any(i["severity"] == "error" for i in issues)
        else "PASS_WITH_LIMITATIONS",
        "issues": issues,
        "facts": facts,
        "static_only": True,
    }


def compose_references(text: str) -> dict[str, dict[str, Any]]:
    """Finite source scanner for repository scalar/alias image/platform and dependency lines.

    Not a YAML parser, interpolation engine or effective Compose validator. It ignores
    env/secret/volume/command bodies and never evaluates interpolation or inheritance.
    """
    anchors: dict[str, str] = {}
    services: dict[str, dict[str, Any]] = {}
    active = False
    current: dict[str, Any] | None = None
    depends = False
    for line in text.splitlines():
        anchor = re.fullmatch(r"x-[\w-]+:\s*&([\w-]+)\s+(.+)", line)
        if anchor:
            anchors[anchor[1]] = anchor[2]
        if line == "services:":
            active = True
            continue
        if line and not line[0].isspace() and not line.startswith("#"):
            active, current = False, None
        if not active:
            continue
        name = re.fullmatch(r"  ([a-z][a-z0-9_.-]*):\s*", line)
        if name:
            current = services.setdefault(name[1], {"depends_on": []})
            depends = False
            continue
        if current is None:
            continue
        scalar = re.fullmatch(r"    (image|platform):\s*(.+)", line)
        if scalar:
            raw = scalar[2].strip().strip("\"'")
            current[scalar[1]] = (
                anchors.get(raw[1:], raw) if raw.startswith("*") else raw
            )
        if re.match(r"    \w", line):
            depends = line.strip() == "depends_on:"
        if depends:
            dependency = re.fullmatch(r"      (?:- ([\w.-]+)|([\w.-]+):)\s*", line)
            if dependency:
                current["depends_on"].append(dependency[1] or dependency[2])
    return services


def migration_inventory(root: Path) -> dict[str, Any]:
    manifest = read_json(root / "infra/local-acceptance/migrations.json")
    rows = manifest["migrations"]
    actual = {
        p.relative_to(root).as_posix()
        for p in (root / "migrations/platform").glob("*.up.sql")
    }
    declared = [r["path"] for r in rows]
    mismatches = []
    for row in rows:
        name = row["path"]
        if name not in actual:
            mismatches.append(
                {
                    "path": name,
                    "code": "MIGRATION_FILE_MISSING",
                    "hint": "Review/restore the registered source file; never invent its SQL or apply order.",
                }
            )
        elif (
            hashlib.sha256(
                (root / name).read_text(encoding="utf-8").encode()
            ).hexdigest()
            != row["sha256"]
        ):
            mismatches.append(
                {
                    "path": name,
                    "code": "MIGRATION_CHECKSUM_MISMATCH",
                    "hint": "Preserve history and review source/snapshot; do not silently recalculate a frozen checksum.",
                }
            )
    numbers = {int(Path(p).name.split("_")[0]) for p in actual}
    return {
        "manifest_count": len(rows),
        "sql_count": len(actual),
        "latest_present": max(numbers, default=0),
        "not_registered": sorted(actual - set(declared)),
        "manifest_mismatches": mismatches,
        "duplicate_entries": len(declared) != len(set(declared)),
        "absent_numbers_not_an_apply_order": sorted(
            set(range(1, max(numbers, default=0) + 1)) - numbers
        ),
    }


def inspect_repository(root: Path) -> dict[str, Any]:
    amd_lock = (root / "infra/images.lock").read_text(encoding="utf-8")
    amd_references = re.findall(r"^    reference: (.+)$", amd_lock, re.MULTILINE)
    amd_versions = re.findall(r"^    version: (.+)$", amd_lock, re.MULTILINE)
    base = compose_references((root / "infra/compose.yaml").read_text(encoding="utf-8"))
    arm = {k: dict(v) for k, v in base.items()}
    for name, fields in compose_references(
        (root / "infra/compose.arm64-dev.yaml").read_text(encoding="utf-8")
    ).items():
        arm.setdefault(name, {}).update(
            {k: v for k, v in fields.items() if k != "depends_on"}
        )
    local = compose_references(
        (root / "infra/local-acceptance/compose.yaml").read_text(encoding="utf-8")
    )
    lock = read_json(root / "infra/images.arm64-dev.lock.json")
    gateway = read_json(
        root / "services/dsh-gateway/forwarding/linux/artifact.lock.json"
    )
    migrations = migration_inventory(root)
    pin_errors = []
    if not amd_references or any(not pinned_image(ref) for ref in amd_references):
        pin_errors.append("AMD64_LOCK_IMAGE_UNPINNED")
    if len(amd_versions) != len(amd_references) or any(
        not exact_version(v) for v in amd_versions
    ):
        pin_errors.append("AMD64_LOCK_VERSION_UNPINNED")
    for profile, services, references in (
        ("amd64_core", base, set(amd_references)),
        ("arm64_dev_core", arm, {row["reference"] for row in lock["images"].values()}),
    ):
        for name, row in services.items():
            if row.get("image") not in references:
                pin_errors.append(
                    profile + ":" + name + ":COMPOSE_LOCK_REFERENCE_MISMATCH"
                )
            if any(dep not in services for dep in row["depends_on"]):
                pin_errors.append(profile + ":" + name + ":COMPOSE_DEPENDENCY_MISSING")
    return {
        "status": "FAIL"
        if migrations["manifest_mismatches"]
        or migrations["duplicate_entries"]
        or pin_errors
        else "PASS_WITH_LIMITATIONS",
        "static_only": True,
        "source_projection_not_effective_compose": {
            "amd64_core": base,
            "arm64_dev_core": arm,
            "local_acceptance": local,
        },
        "arm_lock_qualification_only": lock["qualification_only"],
        "arm_lock_production_consumption": lock["production_consumption"],
        "dsh_linux_target": gateway["target_platform"],
        "dsh_linux_artifact": gateway["artifact"],
        "source_lock_consistency_errors": pin_errors,
        "unresolved_local_acceptance_images": sorted(
            name for name, row in local.items() if not pinned_image(row.get("image"))
        ),
        "migrations": migrations,
        "next_step": "Review omissions against the intended installer scope; no automatic migration order/apply or dependency promotion.",
        "fresh_dual_arch_installation": "NOT_VERIFIED",
        "limits": [
            "No Docker/remote manifest/archive inspection",
            "No env/private config or secret reads",
            "No promotion, installation or migration",
            "Source scanner does not resolve Compose environment or general YAML",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--bundle",
        type=Path,
        help="public metadata JSON only, not full secret-bearing Compose config",
    )
    group.add_argument(
        "--repository",
        action="store_true",
        help="inspect the fixed public source paths; no Docker",
    )
    args = parser.parse_args(argv)
    try:
        report = (
            inspect_repository(ROOT)
            if args.repository
            else check_bundle(read_json(args.bundle))
        )
    except (OSError, ValueError, KeyError, TypeError):
        print(
            json.dumps(
                {
                    "status": "FAIL",
                    "code": "PUBLIC_METADATA_INVALID",
                    "hint": "Use existing public source files or the documented metadata JSON; no env/secrets.",
                }
            )
        )
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
