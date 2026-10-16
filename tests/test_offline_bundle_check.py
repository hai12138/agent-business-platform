"""Public synthetic metadata only. No containers, archive bytes, env or secrets are read."""

import copy
import hashlib
import json
import socket
from pathlib import Path
from typing import Any

import pytest

from tools.offline_bundle_check import (
    ROOT,
    check_bundle,
    compose_references,
    inspect_repository,
    main,
    migration_inventory,
    read_json,
)

FIXTURE = ROOT / "tests/fixtures/offline_bundle/consistent-arm64.json"
SECRET = "SYNTHETIC_SECRET_NOT_FOR_OUTPUT"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_args: Any, **_kwargs: Any) -> None:
        pytest.fail("offline metadata checks cannot use networking")

    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def bundle() -> dict[str, Any]:
    return copy.deepcopy(read_json(FIXTURE))


def codes(report: dict[str, Any]) -> set[str]:
    return {issue["code"] for issue in report["issues"]}


def test_consistent_metadata_never_claims_archives_native_runtime_or_installation() -> (
    None
):
    report = check_bundle(bundle())
    assert report["status"] == "PASS_WITH_LIMITATIONS" and report["static_only"]
    assert report["facts"] == {
        "database": "declared_native_not_verified",
        "application": "declared_native_not_verified",
    }
    assert "ARCHIVE_AND_RUNTIME_NOT_VERIFIED" in codes(report)


@pytest.mark.parametrize(
    "fault,code",
    [
        ("service_arch", "TARGET_PLATFORM_MISMATCH"),
        ("artifact_arch", "ARTIFACT_PLATFORM_MISMATCH"),
        ("mutable_image", "IMAGE_UNPINNED"),
        ("latest_digest", "IMAGE_UNPINNED"),
        ("version", "ARTIFACT_VERSION_UNPINNED"),
        ("archive_hash", "ARCHIVE_CHECKSUM_MISSING"),
        ("dependency", "COMPOSE_DEPENDENCY_MISSING"),
        ("offline_reference", "OFFLINE_ARTIFACT_MISSING"),
        ("path", "ARCHIVE_PATH_INVALID"),
        ("duplicate", "ARTIFACT_DUPLICATE"),
    ],
)
def test_exact_existing_delivery_rules_reject_inconsistent_metadata(
    fault: str, code: str
) -> None:
    value = bundle()
    if fault == "service_arch":
        value["services"]["application"]["platform"] = "linux/amd64"
    elif fault == "artifact_arch":
        value["artifacts"][1]["platform"] = "linux-x64"
    elif fault == "mutable_image":
        value["artifacts"][1]["reference"] = "example.invalid/application:1.0.0"
    elif fault == "latest_digest":
        value["artifacts"][1]["reference"] = (
            "example.invalid/application:latest@sha256:" + "b" * 64
        )
    elif fault == "version":
        value["artifacts"][1]["version"] = None
    elif fault == "archive_hash":
        value["artifacts"][1]["sha256"] = None
    elif fault == "dependency":
        value["services"]["application"]["depends_on"] = ["missing"]
    elif fault == "offline_reference":
        value["artifacts"].pop()
    elif fault == "path":
        value["artifacts"][1]["file"] = "../escape.tar"
    else:
        value["artifacts"].append(copy.deepcopy(value["artifacts"][0]))
    result = check_bundle(value)
    assert result["status"] == "FAIL" and code in codes(result)
    assert all(item["hint"] for item in result["issues"])


def test_explicit_emulation_is_reported_and_never_relabels_gateway_or_claims_native() -> (
    None
):
    value = bundle()
    value["services"]["application"].update(
        platform="linux/amd64", emulation=True, runtime_artifacts=["synthetic-dsh.zip"]
    )
    value["artifacts"][1]["platform"] = "linux/amd64"
    value["artifacts"].append(
        {
            "kind": "gateway",
            "reference": "synthetic-dsh.zip",
            "version": "1.1.0",
            "platform": "linux-x64",
            "file": "runtime/synthetic-dsh.zip",
            "sha256": "e" * 64,
        }
    )
    result = check_bundle(value)
    assert result["status"] == "PASS_WITH_LIMITATIONS"
    assert result["facts"]["application"] == "explicit_emulation"
    assert "EMULATION_NOT_QUALIFIED" in codes(result)
    value["artifacts"][-1]["platform"] = "linux-arm64"
    assert "ARTIFACT_PLATFORM_MISMATCH" in codes(check_bundle(value))


def test_unknown_remote_metadata_stays_unknown_and_partial_dev_profiles_are_allowed() -> (
    None
):
    value = bundle()
    value["artifacts"][1]["platform"] = None
    report = check_bundle(value)
    assert report[
        "status"
    ] == "PASS_WITH_LIMITATIONS" and "ARCHITECTURE_UNKNOWN" in codes(report)
    assert report["facts"]["application"] == "unknown_artifact_architecture"
    value["services"].pop("application")
    value["artifacts"].pop()
    assert check_bundle(value)["status"] == "PASS_WITH_LIMITATIONS"


def test_digest_pinned_family_tag_is_allowed_when_exact_version_is_recorded() -> None:
    value = bundle()
    ref = "example.invalid/database:16-alpine@sha256:" + "a" * 64
    value["services"]["database"]["image"] = value["artifacts"][0]["reference"] = ref
    value["artifacts"][0]["version"] = "16.15-alpine3.24"
    assert check_bundle(value)["status"] == "PASS_WITH_LIMITATIONS"


def test_gateway_archive_cannot_be_used_as_a_compose_image() -> None:
    value = bundle()
    value["artifacts"][1]["kind"] = "gateway"
    result = check_bundle(value)
    assert result["status"] == "FAIL" and "COMPOSE_IMAGE_KIND_MISMATCH" in codes(result)


def test_cli_has_actionable_exit_codes_and_does_not_echo_bad_or_secret_fields(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--bundle", str(FIXTURE)]) == 0
    capsys.readouterr()
    path = tmp_path / "metadata.json"
    value = bundle()
    value["artifacts"][0]["reference"] = SECRET
    path.write_text(json.dumps(value))
    assert main(["--bundle", str(path)]) == 1
    assert SECRET not in capsys.readouterr().out
    path.write_text(json.dumps(value | {"environment": {"password": SECRET}}))
    assert main(["--bundle", str(path)]) == 1
    assert SECRET not in capsys.readouterr().out
    path.write_text('{"schema_version":1,"schema_version":2}')
    assert main(["--bundle", str(path)]) == 2
    assert "PUBLIC_METADATA_INVALID" in capsys.readouterr().out


def test_env_path_rejected_before_any_file_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_args: Any, **_kwargs: Any) -> str:
        pytest.fail("must not read env")

    monkeypatch.setattr(Path, "read_text", forbidden)
    with pytest.raises(ValueError, match="public_json_required"):
        read_json(tmp_path / ".env.json")


def test_finite_compose_scanner_preserves_dependencies_and_never_exports_env_body() -> (
    None
):
    source = (
        "x-db: &db example.invalid/database:1@sha256:"
        + "a" * 64
        + "\nservices:\n  database:\n    image: *db\n    platform: linux/arm64\n    environment:\n      PASSWORD: "
        + SECRET
        + "\n  application:\n    image: ${PUBLIC_IMAGE:?}\n    depends_on:\n      database:\n        condition: service_healthy\nvolumes:\n  data:\n"
    )
    result = compose_references(source)
    assert set(result) == {"database", "application"}
    assert result["database"]["image"].endswith("a" * 64)
    assert result["application"]["depends_on"] == ["database"]
    assert result["application"]["image"] == "${PUBLIC_IMAGE:?}"
    assert SECRET not in json.dumps(result)


def test_migration_inventory_reports_omissions_and_hashes_without_creating_order(
    tmp_path: Path,
) -> None:
    sql = tmp_path / "migrations/platform"
    sql.mkdir(parents=True)
    (sql / "0001_initial.up.sql").write_text("SELECT 1;\n")
    (sql / "0003_later.up.sql").write_text("SELECT 3;\n")
    manifest = tmp_path / "infra/local-acceptance"
    manifest.mkdir(parents=True)
    (manifest / "migrations.json").write_text(
        json.dumps(
            {
                "migrations": [
                    {
                        "path": "migrations/platform/0001_initial.up.sql",
                        "sha256": hashlib.sha256(b"SELECT 1;\n").hexdigest(),
                    }
                ]
            }
        )
    )
    result = migration_inventory(tmp_path)
    assert result["not_registered"] == ["migrations/platform/0003_later.up.sql"]
    assert result["absent_numbers_not_an_apply_order"] == [2]
    assert not result["manifest_mismatches"]
    (sql / "0001_initial.up.sql").write_text("SELECT 2;\n")
    assert (
        migration_inventory(tmp_path)["manifest_mismatches"][0]["code"]
        == "MIGRATION_CHECKSUM_MISMATCH"
    )


def test_repository_inspection_is_static_and_retains_qualification_and_x64_gaps() -> (
    None
):
    report = inspect_repository(ROOT)
    assert report["fresh_dual_arch_installation"] == "NOT_VERIFIED"
    assert (
        report["arm_lock_qualification_only"]
        and not report["arm_lock_production_consumption"]
    )
    assert report["dsh_linux_target"] == "linux-x64"
    assert report["migrations"]["sql_count"] == 72
    assert not report["migrations"]["duplicate_entries"]
    assert report["migrations"]["not_registered"] == [
        "migrations/platform/0060_local_notification_runtime.up.sql",
        "migrations/platform/0068_agent_delivery.up.sql",
        "migrations/platform/0073_agent_intent_real_provider.up.sql",
        "migrations/platform/0074_analyst_failed_turn_feedback.up.sql",
    ]
    assert report["migrations"]["manifest_count"] == 68
    assert report["migrations"]["latest_present"] == 74
    assert not report["migrations"]["manifest_mismatches"]
    assert set(report["source_projection_not_effective_compose"]["arm64_dev_core"]) == {
        "platform-db",
        "keycloak-db",
        "flowable-db",
        "keycloak",
        "flowable",
    }
