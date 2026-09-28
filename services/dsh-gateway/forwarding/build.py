"""Build a canonical standalone archive; standard-library packaging, no runtime checkout."""

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bootstrap_build_tools import PACKAGES, verify_tools  # noqa: E402

COMMIT = "ddefc45fbc7f8e46dd73185e68295696d1297887"
TAG = "dsh-v0.1.6-alpha.2"
UPSTREAM = "https://github.com/deepseek-ai/deepseek-harness.git"
GATE = Path(__file__).resolve().parent


def run(*args: str, cwd: Path | None = None) -> bytes:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, timeout=120).stdout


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
    require(sys.platform == "win32", "builder_platform_mismatch")
    require(git("rev-parse", "HEAD").decode().strip() == COMMIT, "source_commit_mismatch")
    require(
        git("rev-parse", f"{TAG}^{{commit}}").decode().strip() == COMMIT,
        "source_tag_mismatch",
    )
    require(
        git("remote", "get-url", "origin").decode().strip().removesuffix(".git")
        == UPSTREAM.removesuffix(".git"),
        "source_origin_mismatch",
    )
    require(not git("status", "--porcelain"), "source_not_clean")
    require(run("node", "--version").strip() == b"v24.13.0", "node_version_mismatch")
    package = json.loads(git("show", "HEAD:package.json"))
    require(package["version"] == "0.1.6-alpha.2", "source_version_mismatch")
    require(package["packageManager"] == "pnpm@11.7.0", "package_manager_mismatch")
    lock = git("show", "HEAD:pnpm-lock.yaml")
    for _, _, integrity in PACKAGES:
        require(integrity.encode() in lock, "tool_not_in_frozen_lock")
    tool_hashes = verify_tools(tools)
    # Refuse overwrite; each build owns a fresh output directory.
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / "bundle"
    bundle.mkdir()
    run(
        "node",
        str(GATE / "bundle.mjs"),
        str(source),
        str(GATE),
        str(bundle),
        str(tools),
    )
    meta = json.loads((bundle / "metafile.json").read_bytes())
    tracked = set(git("ls-files").decode().splitlines())
    inputs: dict[str, str] = {}
    packages: dict[str, dict[str, str]] = {}
    for name in meta["inputs"]:
        path = (source / name).resolve()
        if path.is_relative_to(source):
            relative = path.relative_to(source).as_posix()
            require(relative in tracked, f"untracked_build_input:{relative}")
            inputs["dsh/" + relative] = git("rev-parse", f"HEAD:{relative}").decode().strip()
            parent = path.parent
            while parent != source and not (parent / "package.json").exists():
                parent = parent.parent
            p = json.loads((parent / "package.json").read_bytes())
            packages[p["name"]] = {
                "version": p["version"],
                "license": p.get("license", "UNVERIFIED"),
                "path": parent.relative_to(source).as_posix(),
                "source_commit": COMMIT,
            }
        else:
            require(path.is_relative_to(GATE / "src"), "input_outside_reviewed_roots")
            inputs["gateway/" + path.relative_to(GATE).as_posix()] = sha(
                path.read_bytes().replace(b"\r\n", b"\n")
            )
    files = {
        "gateway.mjs": (bundle / "gateway.mjs").read_bytes(),
        "runtime/worker.mjs": (bundle / "worker.mjs").read_bytes(),
    }
    # Public llm attribution reads ../package.json; preserve its original metadata/layout.
    files["package.json"] = git("show", "HEAD:packages/llm/llm/package.json")
    files["locks/dsh-pnpm-lock.yaml"] = git("show", "HEAD:pnpm-lock.yaml")
    files["licenses/DSH-LICENSE"] = git("show", "HEAD:LICENSE")
    files["licenses/DSH-THIRD_PARTY_NOTICES.md"] = git("show", "HEAD:THIRD_PARTY_NOTICES.md")
    for relative in sorted(tracked):
        if Path(relative).name.upper().startswith(("LICENSE", "NOTICE")) and any(
            relative.startswith(p["path"] + "/") for p in packages.values()
        ):
            files["licenses/upstream/" + relative] = git("show", f"HEAD:{relative}")
    provenance = {
        "format": "platform-dsh-gateway-artifact/1",
        "gateway_version": "1.1.0",
        "source_url": UPSTREAM,
        "source_commit": COMMIT,
        "source_tag": TAG,
        "dsh_version": package["version"],
        "source_timestamp": git("show", "-s", "--format=%cI", "HEAD").decode().strip(),
        "core_clean": True,
        "runtime": "node@24.13.0",
        "build_tool": "esbuild@0.28.1",
        "package_manager": package["packageManager"],
        "lock_sha256": sha(files["locks/dsh-pnpm-lock.yaml"]),
        "build_command": "python services/dsh-gateway/forwarding/build.py "
        "--source SOURCE --tools TOOLS --output FRESH_OUTPUT",
        "build_tool_archives_sha256": tool_hashes,
        "build_scripts_sha256": {
            name: sha((GATE / name).read_bytes().replace(b"\r\n", b"\n"))
            for name in ("build.py", "bundle.mjs")
        },
        "legacy_tool_verifier_sha256": sha(
            (GATE.parent / "bootstrap_build_tools.py").read_bytes().replace(b"\r\n", b"\n")
        ),
        "build_inputs": inputs,
        "runtime_dependencies": packages,
        "packaging": "ZIP_STORED; sorted names; timestamp 1980-01-01; mode 0644; UTF-8",
        "tool_mode": "platform reference forwarding; lifecycle only; no model/session runtime",
    }
    files["provenance.json"] = canonical(provenance)
    files["contents.sha256.json"] = canonical({name: sha(data) for name, data in files.items()})
    filename = "platform-dsh-gateway-1.1.0-dsh-0.1.6-alpha.2.zip"
    artifact = output / filename
    with zipfile.ZipFile(artifact, "x", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    require(not git("status", "--porcelain"), "core_changed_by_build")
    receipt = {
        "artifact": filename,
        "sha256": sha(artifact.read_bytes()),
        "built_at": datetime.now(UTC).isoformat(),
        "core_diff": "clean",
        "payload_sha256": sha(files["contents.sha256.json"]),
    }
    (output / "build-receipt.json").write_bytes(canonical(receipt))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--tools", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.source.resolve(), args.output.resolve(), args.tools.resolve())))
