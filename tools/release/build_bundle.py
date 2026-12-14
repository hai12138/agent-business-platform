"""Builds an offline install bundle: abp-<kind>-<version>-<arch>.tar.

    python tools/release/build_bundle.py --arch arm64 --kind full --version 0.1.0 --out DIR

Builds abp-platform and abp-edge for the architecture from the committed tree (tools/release/build_context.py),
exports them with `docker save`; `full` also pulls (by the per-arch digests of infra/deploy/release-images.lock.json)
and saves postgres, keycloak and flowable under local tags. The tar holds images/*.tar, compose.yaml, abp, abp.ps1 (Windows entry),
abp.env.example, keycloak-theme/, images.env (flat, read by the abp script), manifest.json and SHA256SUMS.

`--kind patch --base-bundle <full bundle of the previous release>` ships, per image, only the layers the base image
lacks (patch/<name>.patch.tar, patch/patch.list, assemble_patch.py); `abp upgrade` assembles the full images from
the installed ones. Layer digests are reproducible (fixed SOURCE_DATE_EPOCH, rewrite-timestamp)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.deploy import assemble_patch
from tools.release import build_context

SCHEMA = "abp-bundle/1"
# Fixed on purpose (not the commit time): layer digests must not change from build to build.
SOURCE_DATE_EPOCH = "1767225600"
PATCH_IMAGES = ("platform", "edge", "browser-sandbox")
IMAGE_VARIABLES = {
    "platform": "ABP_PLATFORM_IMAGE",
    "edge": "ABP_EDGE_IMAGE",
    "browser-sandbox": "ABP_BROWSER_SANDBOX_IMAGE",
}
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


def copy_ragflow(root: Path, destination: Path) -> None:
    """The RAGFlow mount files; the shell scripts are executed by the containers, whatever mode the
    checkout gave them (a clone on a system without exec bits, or core.fileMode=false)."""
    shutil.copytree(root / "infra/deploy/ragflow", destination / "ragflow")
    for script in (destination / "ragflow").glob("*.sh"):
        script.chmod(0o755)


def smoke_platform(archive: Path, tag: str, arch: str) -> None:
    """Start-up smoke test of the built platform image (offline); a failure stops the build."""
    run("docker", "load", "-i", str(archive))
    smoke_image(tag, arch)


def smoke_image(tag: str, arch: str) -> None:
    result = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "--platform", f"linux/{arch}",
         "--entrypoint", "python", tag, "/opt/abp/app/tools/deploy/smoke_image.py"],
        check=False, text=True, capture_output=True,
    )  # fmt: skip
    print(result.stdout, end="")
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip().splitlines()[-3:]
        raise BundleError(
            f"platform image smoke test failed for {tag}: {' | '.join(tail)}"
        )


class BaseImage(NamedTuple):
    """What a patch needs to know of the base image: its config digest and layer list."""

    config_digest: str
    diff_ids: list[str]


def make_patch(
    base_archive: Path | BaseImage,
    new_archive: Path,
    dest: Path,
    *,
    name: str,
    ref: str,
    arch: str,
) -> dict[str, Any]:
    """One image of a patch bundle: only the layers the base image lacks (an unchanged image ships nothing).

    `dest` is written only when something changed. The returned row goes into the bundle manifest."""
    base = (
        base_archive
        if isinstance(base_archive, BaseImage)
        else assemble_patch.read_archive(base_archive)
    )
    new = assemble_patch.read_archive(new_archive)
    row: dict[str, Any] = {
        "name": name,
        "ref": ref,
        "id": new.config_digest,
        "arch": arch,
        "diff_ids": new.diff_ids,
        "included": [],
        "unchanged": new.config_digest == base.config_digest,
    }
    if row["unchanged"]:
        return row
    known = set(base.diff_ids)
    listed = [f"layers/{assemble_patch.hex_of(d)}" for d in new.diff_ids]
    with tarfile.open(new_archive) as source, tarfile.open(dest, "w") as out:
        for diff_id, member, entry in zip(
            new.diff_ids, new.layer_names, listed, strict=True
        ):
            if diff_id in known or diff_id in row["included"]:
                continue
            info = copy.copy(source.getmember(member))
            info.name = entry
            handle = source.extractfile(member)
            assert handle is not None
            out.addfile(info, handle)
            row["included"].append(diff_id)
        for member_name, data in (
            ("config.json", new.config),
            (
                "manifest.json",
                json.dumps(
                    [{"Config": "config.json", "RepoTags": [ref], "Layers": listed}]
                ).encode(),
            ),
        ):
            info = tarfile.TarInfo(member_name)
            info.size = len(data)
            out.addfile(info, io.BytesIO(data))
    return row


def patch_list(rows: list[dict[str, Any]]) -> str:
    """`name TAB ref TAB unchanged|patched TAB expected rootfs layers (comma separated, trailing comma)`."""
    return "".join(
        "\t".join(
            (
                row["name"],
                row["ref"],
                "unchanged" if row["unchanged"] else "patched",
                "".join(d + "," for d in row["diff_ids"]),
            )
        )
        + "\n"
        for row in rows
    )


def _third_party_of(
    env: dict[str, str], sources: dict[str, str], arch: str, root: Path
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """The third-party images a patch must find unchanged: (variable -> (ref, id), variable -> layer hash)."""
    third: dict[str, tuple[str, str]] = {}
    layers: dict[str, str] = {}
    for item in third_party_refs(root, arch, ""):
        variable = item["variable"]
        fingerprint = env.get(variable.removesuffix("_IMAGE") + "_LAYERS", "")
        if not fingerprint:
            raise BundleError(
                "the base records no layer fingerprints for its third-party images "
                "(built before patch support): use a newer full bundle as the base"
            )
        layers[variable] = fingerprint
        ref, identifier = (
            env.get(variable, ""),
            env.get(variable.removesuffix("_IMAGE") + "_ID", ""),
        )
        if (
            ref != item["local"]
            or not identifier
            or sources.get(item["name"], item["ref"]) != item["ref"]
        ):
            raise BundleError(
                "the third-party images changed since the base: build a full bundle instead"
            )
        third[variable] = (ref, identifier)
    return third, layers


def _parse_env(text: str) -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in text.splitlines()
        if "=" in line and not line.startswith("#")
    )


def base_bundle_info(
    base: Path, arch: str, root: Path
) -> tuple[str, dict[str, tuple[str, str]], dict[str, str]]:
    """(base version, third-party {variable: (ref, id)}, {variable: layer fingerprint}) of a FULL bundle."""
    with tarfile.open(base) as archive:
        try:
            env_text = archive.extractfile("images.env").read().decode()  # type: ignore[union-attr]
            base_rows = json.loads(archive.extractfile("manifest.json").read())[
                "images"
            ]  # type: ignore[union-attr]
        except KeyError as error:
            raise BundleError("--base-bundle is not an abp bundle") from error
    sources = {row["name"]: row["source"] for row in base_rows if "source" in row}
    env = _parse_env(env_text)
    if env.get("ABP_KIND") != "full":
        raise BundleError("--base-bundle must be a full bundle")
    if env.get("ABP_ARCH") != arch:
        raise BundleError(
            f"--base-bundle is for {env.get('ABP_ARCH')}, expected {arch}"
        )
    third, layers = _third_party_of(env, sources, arch, root)
    return env["ABP_VERSION"], third, layers


BASE_INFO_SCHEMA = "abp-base-info/1"


def describe_bundle(bundle: Path) -> dict[str, Any]:
    """The base descriptor of a FULL bundle tar: what `base_info.sh` / `abp base-info` print on a server."""
    import tempfile

    with tarfile.open(bundle) as archive:
        env_text = archive.extractfile("images.env").read().decode()  # type: ignore[union-attr]
        rows = json.loads(archive.extractfile("manifest.json").read())["images"]  # type: ignore[union-attr]
        env = _parse_env(env_text)
        images: dict[str, Any] = {}
        with tempfile.TemporaryDirectory() as temporary:
            for name in PATCH_IMAGES:
                archive.extract(f"images/{name}.tar", temporary, filter="data")
                facts = assemble_patch.read_archive(
                    Path(temporary) / f"images/{name}.tar"
                )
                images[name] = {
                    "ref": env.get(IMAGE_VARIABLES[name], ""),
                    "config_digest": facts.config_digest,
                    "diff_ids": facts.diff_ids,
                }
    return {
        "schema": BASE_INFO_SCHEMA,
        "version": env["ABP_VERSION"],
        "kind": env.get("ABP_KIND", ""),
        "arch": env.get("ABP_ARCH", ""),
        "base_version": env.get("ABP_BASE_VERSION") or env["ABP_VERSION"],
        "env": env,
        "sources": {r["name"]: r["source"] for r in rows if "source" in r},
        "images": images,
    }


class BaseFacts(NamedTuple):
    installed_version: str
    base_version: str
    third: dict[str, tuple[str, str]]
    layers: dict[str, str]
    images: dict[str, BaseImage]


_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


def base_facts_from_descriptor(path: Path, arch: str, root: Path) -> BaseFacts:
    """The same facts `base_bundle_info` plus the base image archives give, from a descriptor captured on
    the server (installed release: a full bundle or a patch on a full base)."""
    try:
        document = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise BundleError(f"--base-info is not readable JSON: {error}") from error
    if not isinstance(document, dict) or document.get("schema") != BASE_INFO_SCHEMA:
        raise BundleError(f"--base-info is not an {BASE_INFO_SCHEMA} document")
    env = document.get("env")
    if not isinstance(env, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in env.items()
    ):
        raise BundleError("--base-info has no images.env map")
    if env.get("ABP_KIND") not in ("full", "patch") or not env.get("ABP_VERSION"):
        raise BundleError(
            "--base-info must describe an installed full or patch release"
        )
    if env.get("ABP_ARCH") != arch:
        raise BundleError(f"--base-info is for {env.get('ABP_ARCH')}, expected {arch}")
    base_version = env.get("ABP_BASE_VERSION") or env["ABP_VERSION"]
    if env["ABP_KIND"] == "patch" and not env.get("ABP_BASE_VERSION"):
        raise BundleError("--base-info of a patch release has no ABP_BASE_VERSION")
    raw_images = document.get("images")
    images: dict[str, BaseImage] = {}
    for name in PATCH_IMAGES:
        entry = raw_images.get(name) if isinstance(raw_images, dict) else None
        digests = entry.get("diff_ids") if isinstance(entry, dict) else None
        config = entry.get("config_digest") if isinstance(entry, dict) else None
        if (
            not isinstance(digests, list)
            or not digests
            or not all(isinstance(d, str) and _DIGEST.match(d) for d in digests)
            or not isinstance(config, str)
            or not config.strip()
        ):
            raise BundleError(f"--base-info has no valid layer list for {name}")
        images[name] = BaseImage(config, list(digests))
    sources = (
        document.get("sources") if isinstance(document.get("sources"), dict) else {}
    )
    third, layers = _third_party_of(env, sources, arch, root)
    return BaseFacts(env["ABP_VERSION"], base_version, third, layers, images)


def base_facts_from_bundle(
    base: Path, arch: str, root: Path, extract_to: Path
) -> BaseFacts:
    """`base_facts_from_descriptor` for a base full bundle tar (the image tars are extracted to read their
    configs and layer lists)."""
    version, third, layers = base_bundle_info(base, arch, root)
    images: dict[str, BaseImage] = {}
    with tarfile.open(base) as archive:
        for name in PATCH_IMAGES:
            archive.extract(f"images/{name}.tar", extract_to, filter="data")
            facts = assemble_patch.read_archive(extract_to / f"images/{name}.tar")
            images[name] = BaseImage(facts.config_digest, facts.diff_ids)
    return BaseFacts(version, version, third, layers, images)


def layers_fingerprint(diff_ids: list[str]) -> str:
    """sha256 of the comma-terminated rootfs layer list: the same text `abp` hashes from
    `docker image inspect --format '{{range .RootFS.Layers}}{{.}},{{end}}'`. Independent of the image store."""
    return hashlib.sha256("".join(d + "," for d in diff_ids).encode()).hexdigest()


def daemon_layers_fingerprint(ref: str) -> str:
    text = run(
        "docker", "image", "inspect", "--format",
        "{{range .RootFS.Layers}}{{.}},{{end}}", ref, capture=True,
    ).strip()  # fmt: skip
    return hashlib.sha256(text.encode()).hexdigest()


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
    base_version: str | None = None,
    layers: dict[str, str] | None = None,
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
    if base_version is not None:
        lines.append(f"ABP_BASE_VERSION={base_version}")
    for variable, (ref, identifier) in third_party.items():
        lines += [
            f"{variable}={ref}",
            f"{variable.removesuffix('_IMAGE')}_ID={identifier}",
        ]
        if layers and variable in layers:
            lines.append(f"{variable.removesuffix('_IMAGE')}_LAYERS={layers[variable]}")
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
    root: Path,
    arch: str,
    kind: str,
    version: str,
    out: Path,
    commit: str,
    base_bundle: Path | None = None,
    base_info: Path | None = None,
) -> Path:
    check_clean(root)
    if base_bundle is not None and base_info is not None:
        raise BundleError("use either --base-bundle or --base-info, not both")
    if (kind == "patch") != (base_bundle is not None or base_info is not None):
        raise BundleError(
            "--kind patch needs --base-bundle or --base-info (and only a patch uses them)"
        )
    head = run("git", "rev-parse", "HEAD", cwd=root, capture=True).strip()
    if (
        commit != "HEAD"
        and run("git", "rev-parse", commit, cwd=root, capture=True).strip() != head
    ):
        raise BundleError(
            "--commit must be the checked-out commit (run from a checkout of it)"
        )
    base_version, base_third, base_layers = "", {}, {}
    base_facts: BaseFacts | None = None
    work = out / f"work-{version}-{arch}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    if kind == "patch":
        if base_info is not None:
            base_facts = base_facts_from_descriptor(base_info, arch, root)
        else:
            assert base_bundle is not None
            base_facts = base_facts_from_bundle(
                base_bundle, arch, root, work / "base-images"
            )
        base_version = base_facts.base_version
        base_third, base_layers = base_facts.third, base_facts.layers
        if base_facts.installed_version == version:
            raise BundleError("the patch version equals the base version")
    context = work / "ctx"
    build_context.make_context(root, context, ref="HEAD", clean_check=True)
    bundle = work / "bundle"
    (bundle / "images").mkdir(parents=True)
    staging = work / "new-images"
    staging.mkdir()
    image_rows: list[dict[str, str]] = []
    # Per-arch tags and a tar output: the build never touches the daemon's tags of another architecture.
    for name, tag, dockerfile, context_dir in (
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
        archive = (staging if kind == "patch" else bundle / "images") / f"{name}.tar"
        run("docker", "buildx", "build", "--platform", f"linux/{arch}", "--build-arg",
            f"SOURCE_DATE_EPOCH={SOURCE_DATE_EPOCH}", "--output",
            f"type=docker,dest={archive},name={tag},rewrite-timestamp=true",
            "-f", str(root / dockerfile), str(context_dir))  # fmt: skip
        identifier, architecture = tar_image_info(archive)
        if architecture != arch:
            raise BundleError(f"{tag} is {architecture}, expected {arch}")
        if name == "platform":
            smoke_platform(archive, tag, arch)
        if kind == "patch":
            assert base_facts is not None
            (bundle / "patch").mkdir(exist_ok=True)
            image_rows.append(
                make_patch(
                    base_facts.images[name],
                    archive,
                    bundle / "patch" / f"{name}.patch.tar",
                    name=name,
                    ref=tag,
                    arch=arch,
                )
            )
            continue
        image_rows.append(
            {"name": name, "ref": tag, "id": identifier, "arch": architecture}
        )
    third: dict[str, tuple[str, str]] = {}
    layers: dict[str, str] = {}
    to_save: list[tuple[str, str, str]] = []
    if kind == "full":
        for item in third_party_refs(root, arch, version):
            run("docker", "pull", "--platform", f"linux/{arch}", item["ref"])
            run("docker", "tag", item["ref"], item["local"])
            third[item["variable"]] = (item["local"], image_id(item["local"]))
            to_save.append((item["local"], item["name"], item["ref"]))
    for ref, name, source in to_save:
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
        saved = bundle / "images" / f"{name}.tar"
        run("docker", "save", "-o", str(saved), ref)
        layers[THIRD_PARTY[name][1]] = layers_fingerprint(
            assemble_patch.read_archive(saved).diff_ids
        )
        image_rows.append(
            {
                "name": name,
                "ref": ref,
                "id": image_id(ref),
                "arch": architecture,
                "source": source,
            }
        )
    if (
        kind == "app"
    ):  # the compose file needs the third-party references and ids to check them on upgrade
        for item in third_party_refs(root, arch, version):
            third[item["variable"]] = (item["local"], "")
    for source, name in (
        ("infra/deploy/compose.yaml", "compose.yaml"),
        ("infra/deploy/abp", "abp"),
        ("infra/deploy/abp.ps1", "abp.ps1"),
        ("infra/deploy/abp.env.example", "abp.env.example"),
    ):
        shutil.copy2(root / source, bundle / name)
    shutil.copytree(
        root / "infra/keycloak/themes/agent-business-platform",
        bundle / "keycloak-theme",
    )
    copy_ragflow(root, bundle)
    if kind == "app":
        previous = _recorded_third_party_ids(root, arch)
        third = {v: (ref, previous.get(v, "")) for v, (ref, _) in third.items()}
        layers = _recorded_third_party_layers(root, arch)
    if kind == "patch":
        third, layers = base_third, base_layers
        shutil.copy2(
            root / "tools/deploy/assemble_patch.py", bundle / "assemble_patch.py"
        )
        (bundle / "patch" / "patch.list").write_text(patch_list(image_rows))
    (bundle / "images.env").write_text(
        images_env(
            version,
            head,
            arch,
            kind,
            third,
            base_version if kind == "patch" else None,
            layers,
        )
    )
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


def _recorded_third_party_ids(root: Path, arch: str) -> dict[str, str]:
    """An app bundle expects the third-party images of the installed full bundle: their ids are read from the
    local tags (built/loaded by an earlier full bundle) so `abp upgrade` can compare them."""
    ids: dict[str, str] = {}
    for key, (_, variable) in THIRD_PARTY.items():
        lock = json.loads((root / "infra/deploy/release-images.lock.json").read_text())[
            "images"
        ][key]
        try:
            ids[variable] = image_id(f"abp-ext/{key}:{lock['version']}-{arch}")
        except BundleError:
            continue
    return ids


def _recorded_third_party_layers(root: Path, arch: str) -> dict[str, str]:
    """Layer fingerprints of the third-party images already loaded for this arch (an app bundle checks them)."""
    result: dict[str, str] = {}
    lock = json.loads((root / "infra/deploy/release-images.lock.json").read_text())[
        "images"
    ]
    for key, (_, variable) in THIRD_PARTY.items():
        try:
            result[variable] = daemon_layers_fingerprint(
                f"abp-ext/{key}:{lock[key]['version']}-{arch}"
            )
        except BundleError:
            continue
    return result


LOCAL_PREFIX = "0.0.0-local."
LOCAL_KEEP = 2


def host_arch() -> str:
    import platform

    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "amd64"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    raise BundleError(f"unsupported host architecture {machine}")


def local_source(root: Path) -> tuple[str, bool]:
    """The revision to build from: a `git stash create` commit when tracked files are modified (the stash
    list is not touched), else HEAD. Untracked files are not part of either."""
    status = run(
        "git", "status", "--porcelain", "--untracked-files=no", cwd=root, capture=True
    )
    if status.strip():
        created = run("git", "stash", "create", cwd=root, capture=True).strip()
        if created:
            return created, True
    return "HEAD", False


def prune_local_images(keep_version: str) -> list[str]:
    """Removes the local image tags of older local builds, keeping the newest LOCAL_KEEP versions
    (the current one included); other images are never touched."""
    listing = run(
        "docker", "images", "--format", "{{.Repository}}:{{.Tag}}", capture=True
    )
    found: dict[str, list[str]] = {}
    for line in listing.splitlines():
        repository, _, tag = line.strip().partition(":")
        if repository in (
            "abp-platform",
            "abp-edge",
            "abp-browser-sandbox",
        ) and tag.startswith(LOCAL_PREFIX):
            version = tag.rsplit("-", 1)[0]
            found.setdefault(version, []).append(line.strip())
    keep = set(sorted(found | {keep_version: []})[-LOCAL_KEEP:]) | {keep_version}
    removed: list[str] = []
    for version, refs in found.items():
        if version in keep:
            continue
        for ref in refs:
            subprocess.run(
                ["docker", "image", "rm", ref], capture_output=True, check=False
            )
            removed.append(ref)
    return removed


def build_local(root: Path, out: Path) -> Path:
    """Builds the images of the working tree for this host and writes an unpacked release directory
    (no image tars): `abp install|upgrade <dir>` accepts it."""
    arch = host_arch()
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    version = f"{LOCAL_PREFIX}{stamp}"
    ref, modified = local_source(root)
    if modified:
        print(
            "build_bundle: building from the modified tracked files (git stash create); new files need `git add`"
        )
    head = run("git", "rev-parse", ref, cwd=root, capture=True).strip()
    work = out.parent / f"local-work-{stamp}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    try:
        context = work / "ctx"
        build_context.make_context(root, context, ref=ref, clean_check=False)
        rows: list[dict[str, str]] = []
        for name, tag, dockerfile, context_dir in (
            ("platform", platform_tag(version, arch), "infra/deploy/platform.Dockerfile", context),
            ("edge", edge_tag(version, arch), "infra/deploy/edge.Dockerfile", work / "webctx"),
            ("browser-sandbox", browser_tag(version, arch), "infra/browser-sandbox/Dockerfile",
             root / "infra/browser-sandbox"),
        ):  # fmt: skip
            run("docker", "buildx", "build", "--platform", f"linux/{arch}", "--load", "-t", tag,
                "--build-arg", f"SOURCE_DATE_EPOCH={SOURCE_DATE_EPOCH}",
                "-f", str(root / dockerfile), str(context_dir))  # fmt: skip
            if name == "platform":
                smoke_image(tag, arch)
            rows.append({"name": name, "ref": tag, "id": image_id(tag), "arch": arch})
        third: dict[str, tuple[str, str]] = {}
        layers: dict[str, str] = {}
        for item in third_party_refs(root, arch, version):
            try:
                image_id(item["local"])
            except BundleError:
                run("docker", "pull", "--platform", f"linux/{arch}", item["ref"])
                run("docker", "tag", item["ref"], item["local"])
            found = run(
                "docker",
                "image",
                "inspect",
                "--format",
                "{{.Architecture}}",
                item["local"],
                capture=True,
            ).strip()
            if found != arch:
                raise BundleError(f"{item['local']} is {found}, expected {arch}")
            third[item["variable"]] = (item["local"], image_id(item["local"]))
            layers[item["variable"]] = daemon_layers_fingerprint(item["local"])
            rows.append({"name": item["name"], "ref": item["local"], "id": third[item["variable"]][1],
                         "arch": arch, "source": item["ref"]})  # fmt: skip
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for source, name in (
        ("infra/deploy/compose.yaml", "compose.yaml"),
        ("infra/deploy/abp", "abp"),
        ("infra/deploy/abp.ps1", "abp.ps1"),
        ("infra/deploy/abp.env.example", "abp.env.example"),
    ):
        shutil.copy2(root / source, out / name)
    shutil.copytree(
        root / "infra/keycloak/themes/agent-business-platform", out / "keycloak-theme"
    )
    copy_ragflow(root, out)
    (out / "images.env").write_text(
        images_env(version, head, arch, "local", third, None, layers)
    )
    files = {
        path.relative_to(out).as_posix(): sha256(path)
        for path in sorted(out.rglob("*")) if path.is_file()
    }  # fmt: skip
    manifest = build_manifest(
        version=version, commit=head, arch=arch, kind="local", images=rows, files=files,
        chain=migrations(root),
    )  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    sums = {
        path.relative_to(out).as_posix(): sha256(path)
        for path in sorted(out.rglob("*")) if path.is_file() and path.name != "SHA256SUMS"
    }  # fmt: skip
    (out / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sums.items())
    )
    removed = prune_local_images(version)
    if removed:
        print(f"build_bundle: removed {len(removed)} images of older local builds")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("amd64", "arm64"))
    parser.add_argument(
        "--kind", choices=("full", "app", "patch", "local"), required=True
    )
    parser.add_argument("--base-bundle", type=Path, default=None)
    parser.add_argument(
        "--base-info",
        type=Path,
        default=None,
        help="base descriptor captured on the server (tools/release/base_info.sh) instead of a base bundle",
    )
    parser.add_argument("--version")
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--out", type=Path, default=None)
    arguments = parser.parse_args(argv)
    if arguments.kind == "local":
        out = (arguments.out or ROOT / ".local/release/local").resolve()
        try:
            print(build_local(ROOT, out))
        except (BundleError, build_context.ContextError) as error:
            print(f"build_bundle: {error}", file=sys.stderr)
            return 1
        return 0
    if arguments.arch is None or arguments.version is None:
        parser.error("--arch and --version are required for this kind")
    if arguments.out is None:
        parser.error("--out is required for this kind")
    arguments.out.mkdir(parents=True, exist_ok=True)
    try:
        target = build(
            ROOT,
            arguments.arch,
            arguments.kind,
            arguments.version,
            arguments.out.resolve(),
            arguments.commit,
            arguments.base_bundle.resolve() if arguments.base_bundle else None,
            arguments.base_info.resolve() if arguments.base_info else None,
        )
    except BundleError as error:
        print(f"build_bundle: {error}", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
