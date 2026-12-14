"""SHA256SUMS and 部署步骤.md for a build output directory; also reads a bundle's images.env.

    bundle_notes.py info <bundle.tar>                      -> prints `arch=<arch> version=<version> kind=<kind>`
    bundle_notes.py write <out-dir> <full|patch> <version> [--base-version V] [--installed V]

Standard library only. The notes come from one template, deploy-steps.template.md, with the section for
the kind selected by <!--full-->…<!--/full--> and <!--patch-->…<!--/patch--> markers.
"""

from __future__ import annotations

import hashlib
import re
import sys
import tarfile
from pathlib import Path

TEMPLATE = Path(__file__).with_name("deploy-steps.template.md")


def read_env(bundle: Path) -> dict[str, str]:
    with tarfile.open(bundle) as archive:
        member = archive.extractfile("images.env")
        if member is None:
            raise SystemExit(f"{bundle} has no images.env: not an abp bundle")
        text = member.read().decode()
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def sums(out: Path) -> list[str]:
    lines = []
    for tar in sorted(out.glob("abp-*.tar")):
        digest = hashlib.sha256()
        with tar.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        lines.append(f"{digest.hexdigest()}  {tar.name}")
    return lines


def render(
    kind: str,
    version: str,
    base_version: str | None,
    archs: list[str],
    installed: str | None = None,
) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    for marker, keep in (("onbase", installed is None), ("oninstalled", installed is not None)):
        if keep:
            text = text.replace(f"<!--{marker}-->", "").replace(f"<!--/{marker}-->", "")
        else:
            text = re.sub(rf"<!--{marker}-->.*?<!--/{marker}-->", "", text, flags=re.DOTALL)
    for other in ("full", "patch"):
        if other == kind:
            text = text.replace(f"<!--{other}-->", "").replace(f"<!--/{other}-->", "")
        else:
            text = re.sub(rf"<!--{other}-->.*?<!--/{other}-->\n?", "", text, flags=re.DOTALL)
    arch = "amd64" if "amd64" in archs else archs[0]
    values = {
        "VERSION": version,
        "BASE": base_version or "",
        "INSTALLED": installed or "",
        "KIND": kind,
        "ARCH": arch,
        "ARCHS": " / ".join(archs),
    }
    for key, value in values.items():
        text = text.replace(f"@{key}@", value)
    return text


def write(
    out: Path,
    kind: str,
    version: str,
    base_version: str | None,
    installed: str | None = None,
) -> None:
    lines = sums(out)
    if not lines:
        raise SystemExit(f"no abp-*.tar in {out}")
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    archs = sorted(
        {
            m.group(1)
            for line in lines
            if (m := re.search(r"-(amd64|arm64)\.tar$", line))
        }
    )
    (out / "部署步骤.md").write_text(
        render(kind, version, base_version, archs, installed), encoding="utf-8"
    )


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "info":
        env = read_env(Path(argv[2]))
        print(
            f"arch={env['ABP_ARCH']} version={env['ABP_VERSION']} kind={env['ABP_KIND']}"
        )
        return 0
    if len(argv) >= 5 and argv[1] == "write":
        base = (
            argv[argv.index("--base-version") + 1] if "--base-version" in argv else None
        )
        installed = argv[argv.index("--installed") + 1] if "--installed" in argv else None
        write(Path(argv[2]), argv[3], argv[4], base, installed)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
