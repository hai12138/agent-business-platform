"""Offline installation with an out-of-band artifact digest and closed contents."""

import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath


def install(artifact: Path, expected: str, output: Path) -> None:
    payload = artifact.read_bytes()
    if (
        not re.fullmatch(r"[0-9a-f]{64}", expected)
        or hashlib.sha256(payload).hexdigest() != expected
    ):
        raise ValueError("artifact_sha256_mismatch")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files: dict[str, bytes] = {}
        total = 0
        for entry in archive.infolist():
            name = entry.filename
            path = PurePosixPath(name)
            total += entry.file_size
            if (
                name in files
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or ":" in name
                or entry.is_dir()
                or str(path) != name
                or total > 32 * 1024 * 1024
                or entry.external_attr >> 16 != 0o100644
            ):
                raise ValueError("unsafe_artifact_entry")
            files[name] = archive.read(entry)
    manifest = json.loads(files["contents.sha256.json"])
    if not isinstance(manifest, dict) or set(files) != set(manifest) | {
        "contents.sha256.json"
    }:
        raise ValueError("artifact_contents_mismatch")
    for name, digest in manifest.items():
        if hashlib.sha256(files[name]).hexdigest() != digest:
            raise ValueError("artifact_contents_mismatch")
    provenance = json.loads(files["provenance.json"])
    if (
        provenance["format"] != "platform-dsh-gateway-artifact/1"
        or provenance["source_commit"] != "ddefc45fbc7f8e46dd73185e68295696d1297887"
        or provenance["source_tag"] != "dsh-v0.1.6-alpha.2"
        or provenance["runtime"] != "node@24.13.0"
        or provenance["core_clean"] is not True
    ):
        raise ValueError("artifact_provenance_mismatch")
    # Nothing is written until every check succeeds; never merge into an existing install.
    output.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    install(args.artifact, args.sha256, args.output)
    print(json.dumps({"status": "installed", "sha256": args.sha256}))
