"""Reproducible build of the DSH agent-session host bundle from the locked DSH source.

Inputs are explicit: a clean DSH checkout at the pinned commit, Node, the rolldown tools installed by
bootstrap_build_tools.py, and DSH's locked typescript@6.0.3. Output: bundle, closure listing, manifest
fragment with bundle sha256. Two builds from the same inputs produce an identical bundle.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMIT = "ddefc45fbc7f8e46dd73185e68295696d1297887"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(node: Path, dsh: Path, tools: Path, output: Path) -> dict[str, object]:
    head = subprocess.run(["git", "-C", str(dsh), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if head != COMMIT:
        raise ValueError("dsh_source_commit_mismatch")
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / "agent-host.mjs"
    typescript = dsh / "node_modules/.pnpm/typescript@6.0.3/node_modules/typescript"
    closure = subprocess.run(
        [str(node), str(HERE / "build.mjs"), str(HERE), str(bundle), str(tools / "node_modules/rolldown"), str(dsh), str(typescript)],
        capture_output=True, text=True, check=True,
    ).stdout
    (output / "closure.json").write_text(closure, encoding="utf-8")
    manifest = {
        "format": "platform-dsh-agent-session-artifact/1",
        "dsh_commit": COMMIT,
        "node": str(node),
        "bundle": str(bundle),
        "bundle_sha256": sha(bundle),
        "profile": str(HERE / "deny-network.sb"),
        "profile_sha256": sha(HERE / "deny-network.sb"),
        "source_sha256": sha(HERE / "src/agent-host.ts"),
    }
    (output / "agent-session-artifact.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("node", "dsh", "tools", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.node, args.dsh, args.tools, args.output), indent=1))


if __name__ == "__main__":
    main()
