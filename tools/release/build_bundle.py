"""Builds an offline install bundle: abp-<kind>-<version>-<arch>.tar.

    python tools/release/build_bundle.py --arch arm64 --kind full --version 0.1.0 --out DIR

Builds abp-platform and abp-edge for the architecture from the committed tree (tools/release/build_context.sh),
exports them with `docker save`; `full` also pulls (by the per-arch digests of infra/deploy/release-images.lock.json)
and saves postgres, keycloak and flowable under local tags. The tar holds images/*.tar, compose.yaml, abp,
abp.env.example, keycloak-theme/, images.env (flat, read by the abp script), manifest.json and SHA256SUMS."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "abp-bundle/1"
PACKAGED = (
    "apps/api/agent_platform_api",
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "services/workflow-adapter",
    "services/dsh-gateway/model-validation",
    "tools/local_runtime",
    "tools/local_acceptance",
    "tools/deploy",
    "tools/release",
    "migrations",
    "infra/local-acceptance",
    "infra/deploy",
    "infra/keycloak",
    "infra/browser-sandbox",
    "contracts",
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "apps/web",
)
THIRD_PARTY = {  # lock key -> (repository, images.env variable)
    "postgres": ("docker.io/library/postgres", "ABP_POSTGRES_IMAGE"),
    "keycloak": ("quay.io/keycloak/keycloak", "ABP_KEYCLOAK_IMAGE"),
    "flowable-rest": ("docker.io/flowable/flowable-rest", "ABP_FLOWABLE_IMAGE"),
    "ragflow": ("docker.io/infiniflow/ragflow", "ABP_RAGFLOW_IMAGE"),
    "elasticsearch": ("docker.io/library/elasticsearch", "ABP_ES_IMAGE"),
    "mysql": ("docker.io/library/mysql", "ABP_MYSQL_IMAGE"),
    "silo": ("docker.io/pgsty/silo", "ABP_MINIO_IMAGE"),
    "nats": ("docker.io/library/nats", "ABP_NATS_IMAGE"),
    "kvrocks": ("docker.io/apache/kvrocks", "ABP_KVROCKS_IMAGE"),
}


class BundleError(Exception):
    pass


def run(*command: str, cwd: Path | None = None, capture: bool = False) -> str:
    result = subprocess.run(
        command, cwd=cwd, check=False, text=True, capture_output=capture
    )
    if result.returncode != 0:
        raise BundleError(
            f"command failed ({result.returncode}): {' '.join(command[:4])}"
        )
    return result.stdout if capture else ""


def check_clean(root: Path) -> None:
    """Refuses uncommitted changes (tracked) in the packaged paths."""
    status = run(
        "git", "status", "--porcelain", "--untracked-files=no", "--", *PACKAGED,
        cwd=root, capture=True,
    )  # fmt: skip
    if status.strip():
        raise BundleError("uncommitted changes in packaged paths:\n" + status)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def migrations(root: Path) -> list[dict[str, str]]:
    raw = json.loads((root / "infra/local-acceptance/migrations.json").read_text())
    return [
        {"path": entry["path"], "sha256": entry["sha256"]}
        for entry in raw["chain"]
        if "path" in entry
    ]


def platform_tag(version: str, arch: str) -> str:
    return f"abp-platform:{version}-{arch}"


def edge_tag(version: str, arch: str) -> str:
    return f"abp-edge:{version}-{arch}"


def browser_tag(version: str, arch: str) -> str:
    return f"abp-browser-sandbox:{version}-{arch}"


def tar_image_info(archive: Path) -> tuple[str, str]:
    """(image id, architecture) of a `type=docker` / `docker save` tar, read from its manifest and config."""
    with tarfile.open(archive) as tar:
        manifest = json.loads(tar.extractfile("manifest.json").read())  # type: ignore[union-attr]
        config_path = manifest[0]["Config"]
        config = json.loads(tar.extractfile(config_path).read())  # type: ignore[union-attr]
    return "sha256:" + Path(config_path).name.removeprefix("sha256:").split(".")[
        0
    ], config["architecture"]


def image_id(ref: str) -> str:
    return run(
        "docker", "image", "inspect", "--format", "{{.Id}}", ref, capture=True
    ).strip()


def build_manifest(
    *, version: str, commit: str, arch: str, kind: str, images: list[dict[str, str]],
    files: dict[str, str], chain: list[dict[str, str]], created: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    return {
        "schema": SCHEMA,
        "version": version,
        "commit": commit,
        "arch": arch,
        "kind": kind,
        "created": created or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "images": images,
        "migrations": chain,
        "files": dict(sorted(files.items())),
    }


def images_env(
    version: str,
    commit: str,
    arch: str,
    kind: str,
    third_party: dict[str, tuple[str, str]],
) -> str:
    lines = [
        f"ABP_VERSION={version}",
        f"ABP_COMMIT={commit}",
        f"ABP_ARCH={arch}",
        f"ABP_KIND={kind}",
        f"ABP_PLATFORM_IMAGE={platform_tag(version, arch)}",
        f"ABP_EDGE_IMAGE={edge_tag(version, arch)}",
        f"ABP_BROWSER_SANDBOX_IMAGE={browser_tag(version, arch)}",
    ]
    for variable, (ref, identifier) in third_party.items():
        lines += [
            f"{variable}={ref}",
            f"{variable.removesuffix('_IMAGE')}_ID={identifier}",
        ]
    return "\n".join(lines) + "\n"


def third_party_refs(root: Path, arch: str, version: str) -> list[dict[str, str]]:
    lock = json.loads((root / "infra/deploy/release-images.lock.json").read_text())[
        "images"
    ]
    result = []
    for key, (repository, variable) in THIRD_PARTY.items():
        digest = lock[key].get(f"linux/{arch}")
        if not digest:
            raise BundleError(f"no {arch} digest for {key} in release-images.lock.json")
        local = f"abp-ext/{key}:{lock[key]['version']}-{arch}"
        result.append(
            {
                "name": key,
                "ref": f"{repository}@{digest}",
                "local": local,
                "variable": variable,
            }
        )
    del version
    return result


def build(
    root: Path, arch: str, kind: str, version: str, out: Path, commit: str
) -> Path:
    check_clean(root)
    head = run("git", "rev-parse", "HEAD", cwd=root, capture=True).strip()
    if (
        commit != "HEAD"
        and run("git", "rev-parse", commit, cwd=root, capture=True).strip() != head
    ):
        raise BundleError(
            "--commit must be the checked-out commit (run from a checkout of it)"
        )
    work = out / f"work-{version}-{arch}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    context = work / "ctx"
    run("sh", str(root / "tools/release/build_context.sh"), str(context), cwd=root)
    bundle = work / "bundle"
    (bundle / "images").mkdir(parents=True)
    image_rows: list[dict[str, str]] = []
    # Per-arch tags and a tar output: the build never touches the daemon's tags of another architecture.
    for name, tag, dockerfile, build_context in (
        (
            "platform",
            platform_tag(version, arch),
            "infra/deploy/platform.Dockerfile",
            context,
        ),
        (
            "edge",
            edge_tag(version, arch),
            "infra/deploy/edge.Dockerfile",
            work / "webctx",
        ),
        (
            "browser-sandbox",
            browser_tag(version, arch),
            "infra/browser-sandbox/Dockerfile",
            root / "infra/browser-sandbox",
        ),
    ):
        archive = bundle / "images" / f"{name}.tar"
        run("docker", "buildx", "build", "--platform", f"linux/{arch}", "--output",
            f"type=docker,dest={archive},name={tag}", "-f", str(root / dockerfile), str(build_context))  # fmt: skip
        identifier, architecture = tar_image_info(archive)
        if architecture != arch:
            raise BundleError(f"{tag} is {architecture}, expected {arch}")
        image_rows.append(
            {"name": name, "ref": tag, "id": identifier, "arch": architecture}
        )
    third: dict[str, tuple[str, str]] = {}
    to_save: list[tuple[str, str]] = []
    if kind == "full":
        for item in third_party_refs(root, arch, version):
            run("docker", "pull", "--platform", f"linux/{arch}", item["ref"])
            run("docker", "tag", item["ref"], item["local"])
            third[item["variable"]] = (item["local"], image_id(item["local"]))
            to_save.append((item["local"], item["name"]))
    for ref, name in to_save:
        architecture = run(
            "docker",
            "image",
            "inspect",
            "--format",
            "{{.Architecture}}",
            ref,
            capture=True,
        ).strip()
        if architecture != arch:
            raise BundleError(f"{ref} is {architecture}, expected {arch}")
        run("docker", "save", "-o", str(bundle / "images" / f"{name}.tar"), ref)
        image_rows.append(
            {"name": name, "ref": ref, "id": image_id(ref), "arch": architecture}
        )
    if (
        kind == "app"
    ):  # the compose file needs the third-party references and ids to check them on upgrade
        for item in third_party_refs(root, arch, version):
            third[item["variable"]] = (item["local"], "")
    for source, name in (
        ("infra/deploy/compose.yaml", "compose.yaml"),
        ("infra/deploy/abp", "abp"),
        ("infra/deploy/abp.env.example", "abp.env.example"),
    ):
        shutil.copy2(root / source, bundle / name)
    shutil.copytree(
        root / "infra/keycloak/themes/agent-business-platform",
        bundle / "keycloak-theme",
    )
    shutil.copytree(root / "infra/deploy/ragflow", bundle / "ragflow")
    if kind == "app":
        previous = _recorded_third_party_ids(root)
        third = {v: (ref, previous.get(v, "")) for v, (ref, _) in third.items()}
    (bundle / "images.env").write_text(images_env(version, head, arch, kind, third))
    files = {
        path.relative_to(bundle).as_posix(): sha256(path)
        for path in sorted(bundle.rglob("*")) if path.is_file()
    }  # fmt: skip
    manifest = build_manifest(
        version=version, commit=head, arch=arch, kind=kind, images=image_rows, files=files,
        chain=migrations(root),
    )  # fmt: skip
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    sums = {
        path.relative_to(bundle).as_posix(): sha256(path)
        for path in sorted(bundle.rglob("*")) if path.is_file() and path.name != "SHA256SUMS"
    }  # fmt: skip
    (bundle / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sums.items())
    )
    target = out / f"abp-{kind}-{version}-{arch}.tar"
    with tarfile.open(target, "w") as archive:
        for path in sorted(bundle.rglob("*")):
            archive.add(
                path, arcname=path.relative_to(bundle).as_posix(), recursive=False
            )
    shutil.rmtree(work)
    return target


def _recorded_third_party_ids(root: Path) -> dict[str, str]:
    """An app bundle expects the third-party images of the installed full bundle: their ids are read from the
    local tags (built/loaded by an earlier full bundle) so `abp upgrade` can compare them."""
    ids: dict[str, str] = {}
    for key, (_, variable) in THIRD_PARTY.items():
        lock = json.loads((root / "infra/deploy/release-images.lock.json").read_text())[
            "images"
        ][key]
        for arch in ("arm64", "amd64"):
            try:
                ids[variable] = image_id(f"abp-ext/{key}:{lock['version']}-{arch}")
                break
            except BundleError:
                continue
    return ids


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("amd64", "arm64"), required=True)
    parser.add_argument("--kind", choices=("full", "app"), required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args(argv)
    arguments.out.mkdir(parents=True, exist_ok=True)
    try:
        target = build(
            ROOT,
            arguments.arch,
            arguments.kind,
            arguments.version,
            arguments.out.resolve(),
            arguments.commit,
        )
    except BundleError as error:
        print(f"build_bundle: {error}", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
