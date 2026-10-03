"""Host Git/packaging plus pinned, network-disabled Linux esbuild. Windows builders stay frozen."""

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from prepare_tools import PACKAGES, verify

TARGET = Path(__file__).resolve().parent
GATE = TARGET.parent
ROOT = TARGET.parents[3]
COMMIT = "ddefc45fbc7f8e46dd73185e68295696d1297887"
TAG = "dsh-v0.1.6-alpha.2"
UPSTREAM = "https://github.com/deepseek-ai/deepseek-harness.git"
NODE_IMAGE = ("docker.io/library/node:24.13.0-bookworm-slim@sha256:"
              "46feb5752989c05b8606e6323fbbc3db667d14ade1c24f5d0d44d9ca9909d607")


def run(*args: str) -> bytes:
    return subprocess.run(args, check=True, capture_output=True, timeout=120).stdout


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError(code)


def build(source: Path, output: Path, tools: Path) -> dict[str, str]:
    def git(*args: str) -> bytes:
        return run("git", "-C", str(source), *args)

    require(sys.version_info[:3] == (3, 12, 7), "python_version_mismatch")
    require(source.is_relative_to(ROOT), "readonly_workspace_source_required")
    require(git("rev-parse", "HEAD").decode().strip() == COMMIT, "source_commit_mismatch")
    require(git("rev-parse", TAG + "^{commit}").decode().strip() == COMMIT, "source_tag_mismatch")
    require(git("remote", "get-url", "origin").decode().strip().removesuffix(".git")
            == UPSTREAM.removesuffix(".git"), "source_origin_mismatch")
    require(not git("status", "--porcelain"), "source_not_clean")
    package = json.loads(git("show", "HEAD:package.json"))
    require(package["version"] == "0.1.6-alpha.2", "source_version_mismatch")
    require(package["packageManager"] == "pnpm@11.7.0", "package_manager_mismatch")
    lock = git("show", "HEAD:pnpm-lock.yaml")
    # The new target binary is explicitly approved by CR-S5-RMD-001 A2; the common
    # esbuild package still has to be a member of the frozen upstream lock.
    require(PACKAGES[0][2].encode() in lock, "tool_not_in_frozen_lock")
    tool_hashes = verify(tools)
    image = json.loads(run("docker", "image", "inspect", NODE_IMAGE))[0]
    require(image["Os"] == "linux" and image["Architecture"] == "amd64",
            "linux_image_target_mismatch")
    require(image["Id"] == "sha256:" + NODE_IMAGE.split("@sha256:")[1], "linux_image_pin_mismatch")
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / "bundle"
    bundle.mkdir()
    source_linux = "/workspace/" + source.relative_to(ROOT).as_posix()
    gate_linux = "/workspace/" + GATE.relative_to(ROOT).as_posix()
    # Only this unique container is automatically removed. No ports, network access,
    # shared writable source or package installation are part of the build.
    run("docker", "run", "--rm", "--name", "s5-linux-build-" + uuid4().hex,
        "--label", "platform.gateway.target=linux-x64", "--network", "none", "--read-only",
        "--tmpfs", "/tmp", "--mount", f"type=bind,src={ROOT},dst=/workspace,readonly",
        "--mount", f"type=bind,src={tools},dst=/tools,readonly",
        "--mount", f"type=bind,src={bundle},dst=/output",
        NODE_IMAGE, "node", gate_linux + "/linux/bundle.mjs",
        source_linux, gate_linux, "/output", "/tools")
    meta = json.loads((bundle / "metafile.json").read_bytes())
    tracked = set(git("ls-files").decode().splitlines())
    inputs: dict[str, str] = {}
    packages: dict[str, dict[str, str]] = {}
    for name in meta["inputs"]:
        path = (ROOT / name.removeprefix("/workspace/") if name.startswith("/workspace/")
                else source / name).resolve()
        if path.is_relative_to(source):
            relative = path.relative_to(source).as_posix()
            require(relative in tracked, "untracked_build_input:" + relative)
            inputs["dsh/" + relative] = git("rev-parse", "HEAD:" + relative).decode().strip()
            parent = path.parent
            while parent != source and not (parent / "package.json").exists():
                parent = parent.parent
            p = json.loads((parent / "package.json").read_bytes())
            packages[p["name"]] = {"version": p["version"], "license": p.get("license", "UNVERIFIED"),
                                   "path": parent.relative_to(source).as_posix(),
                                   "source_commit": COMMIT}
        else:
            require(path.is_relative_to(GATE / "src"), "input_outside_reviewed_roots")
            inputs["gateway/" + path.relative_to(GATE).as_posix()] = sha(
                path.read_bytes().replace(b"\r\n", b"\n"))
    files = {"gateway.mjs": (TARGET / "launcher.mjs").read_bytes().replace(b"\r\n", b"\n"),
             "gateway-runtime.mjs": (bundle / "gateway.mjs").read_bytes(),
             "runtime/worker.mjs": (bundle / "worker.mjs").read_bytes(),
             "package.json": git("show", "HEAD:packages/llm/llm/package.json"),
             "locks/dsh-pnpm-lock.yaml": lock,
             "licenses/DSH-LICENSE": git("show", "HEAD:LICENSE"),
             "licenses/DSH-THIRD_PARTY_NOTICES.md": git("show", "HEAD:THIRD_PARTY_NOTICES.md")}
    for relative in sorted(tracked):
        if Path(relative).name.upper().startswith(("LICENSE", "NOTICE")) and any(
            relative.startswith(p["path"] + "/") for p in packages.values()
        ):
            files["licenses/upstream/" + relative] = git("show", "HEAD:" + relative)
    provenance = {
        "format": "platform-dsh-gateway-artifact/1", "gateway_version": "1.1.0",
        "target_platform": "linux-x64", "bundle_platform": "linux-x64",
        "packaging_platform": sys.platform, "packaging_python": "3.12.7",
        "source_url": UPSTREAM, "source_commit": COMMIT, "source_tag": TAG,
        "dsh_version": package["version"], "source_timestamp": git(
            "show", "-s", "--format=%cI", "HEAD").decode().strip(),
        "core_clean": True, "runtime": "node@24.13.0", "build_tool": "esbuild@0.28.1",
        "bundle_image": NODE_IMAGE, "package_manager": package["packageManager"],
        "lock_sha256": sha(lock), "build_tool_archives_sha256": tool_hashes,
        "build_scripts_sha256": {name: sha((TARGET / name).read_bytes().replace(b"\r\n", b"\n"))
                                 for name in ("build.py", "bundle.mjs", "launcher.mjs", "prepare_tools.py")},
        "legacy_tool_verifier_sha256": sha((GATE.parent / "bootstrap_build_tools.py").read_bytes()
                                           .replace(b"\r\n", b"\n")),
        "build_inputs": inputs, "runtime_dependencies": packages, "runtime_external_packages": [],
        "packaging": "ZIP_STORED; sorted names; timestamp 1980-01-01; mode 0644; UTF-8",
        "tool_mode": "platform reference forwarding; lifecycle only; no model/session runtime",
    }
    files["provenance.json"] = canonical(provenance)
    files["contents.sha256.json"] = canonical({name: sha(data) for name, data in files.items()})
    filename = "platform-dsh-gateway-1.1.0-linux-x64-dsh-0.1.6-alpha.2.zip"
    artifact = output / filename
    with zipfile.ZipFile(artifact, "x", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    require(not git("status", "--porcelain"), "core_changed_by_build")
    receipt = {"artifact": filename, "sha256": sha(artifact.read_bytes()),
               "payload_sha256": sha(files["contents.sha256.json"]), "core_diff": "clean",
               "built_at": datetime.now(UTC).isoformat()}
    (output / "build-receipt.json").write_bytes(canonical(receipt))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "tools", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source.resolve(), args.output.resolve(), args.tools.resolve())))
