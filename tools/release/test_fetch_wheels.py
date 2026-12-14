import hashlib
import io
import json
from pathlib import Path

import pytest

from tools.release import bundle_notes
from tools.release import fetch_wheels as fw

FILES = {
    "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl": b"x86",
    "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": b"arm",
    "pytz-2026.5-py2.py3-none-any.whl": b"tz",
}


def lock(tmp_path: Path, tamper: str | None = None) -> Path:
    entries = []
    for name, key in (
        (
            "opening-hours-x86_64",
            "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        ),
        (
            "opening-hours-aarch64",
            "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
        ),
        ("pytz", "pytz-2026.5-py2.py3-none-any.whl"),
    ):
        data = b"tampered" if key == tamper else FILES[key]
        entries.append(
            {
                "name": name,
                "path": "/opt/abp/calendar/" + key,
                "sha256": hashlib.sha256(FILES[key]).hexdigest(),
            }
        )
        del data
    path = tmp_path / "lock.json"
    path.write_text(json.dumps({"artifacts": entries}))
    return path


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fake_pypi(calls: list[str], served: dict[str, bytes]):
    def fetch(url: str, timeout: int = 0):
        calls.append(url)
        if url.startswith("https://pypi.org/pypi/"):
            return Response(
                json.dumps(
                    {
                        "urls": [
                            {"filename": n, "url": "https://files/" + n} for n in served
                        ]
                    }
                ).encode()
            )
        return Response(served[url.removeprefix("https://files/")])

    return fetch


def test_downloads_verifies_and_then_reuses_the_cache(tmp_path: Path) -> None:
    calls: list[str] = []
    args = {
        "lock_path": lock(tmp_path),
        "cache": tmp_path / "cache",
        "fetch": fake_pypi(calls, FILES),
    }
    out = fw.fetch_wheels(tmp_path / "out", **args)
    assert {p.name for p in out} == set(FILES) and any("pypi.org" in c for c in calls)
    calls.clear()
    fw.fetch_wheels(tmp_path / "out2", **args)
    assert calls == []


def test_a_wheel_that_differs_from_the_lock_is_fatal(tmp_path: Path) -> None:
    served = dict(FILES)
    served["pytz-2026.5-py2.py3-none-any.whl"] = b"evil"
    with pytest.raises(fw.WheelError, match="differs"):
        fw.fetch_wheels(
            tmp_path / "out",
            lock_path=lock(tmp_path),
            cache=tmp_path / "cache",
            fetch=fake_pypi([], served),
        )
    assert not (tmp_path / "cache" / "pytz-2026.5-py2.py3-none-any.whl").exists()


def test_the_offline_directory_is_used_and_never_falls_back_to_the_network(
    tmp_path: Path,
) -> None:
    offline = tmp_path / "offline"
    offline.mkdir()
    for name, data in FILES.items():
        (offline / name).write_bytes(data)
    calls: list[str] = []
    fw.fetch_wheels(
        tmp_path / "out",
        lock_path=lock(tmp_path),
        cache=tmp_path / "c",
        wheel_dir=offline,
        fetch=fake_pypi(calls, {}),
    )
    assert calls == []
    (offline / "pytz-2026.5-py2.py3-none-any.whl").write_bytes(b"other")
    with pytest.raises(fw.WheelError, match="ABP_WHEEL_DIR"):
        fw.fetch_wheels(
            tmp_path / "out3",
            lock_path=lock(tmp_path),
            cache=tmp_path / "c2",
            wheel_dir=offline,
            fetch=fake_pypi(calls, {}),
        )


def test_unreachable_pypi_points_at_the_offline_override(tmp_path: Path) -> None:
    def broken(url: str, timeout: int = 0):
        raise OSError("no network")

    with pytest.raises(fw.WheelError, match="ABP_WHEEL_DIR"):
        fw.fetch_wheels(
            tmp_path / "out",
            lock_path=lock(tmp_path),
            cache=tmp_path / "c",
            fetch=broken,
        )


def test_notes_choose_the_section_of_the_kind(tmp_path: Path) -> None:
    (tmp_path / "abp-full-1.0.15-amd64.tar").write_bytes(b"a")
    (tmp_path / "abp-full-1.0.15-arm64.tar").write_bytes(b"b")
    bundle_notes.write(tmp_path, "full", "1.0.15", None)
    sums = (tmp_path / "SHA256SUMS").read_text().splitlines()
    assert len(sums) == 2 and sums[0].endswith("abp-full-1.0.15-amd64.tar")
    full = (tmp_path / "部署步骤.md").read_text(encoding="utf-8")
    assert "全量包安装" in full and "补丁升级" not in full and "@" not in full
    patch = bundle_notes.render("patch", "1.0.15", "1.0.5", ["arm64"])
    assert (
        "基础版本 1.0.5" in patch
        and "全量包安装" not in patch
        and "abp-patch-1.0.15-arm64.tar" in patch
    )


def test_a_patch_from_a_base_descriptor_names_the_exact_installed_version() -> None:
    generic = bundle_notes.render("patch", "1.1.2", "1.0.5", ["amd64"])
    exact = bundle_notes.render("patch", "1.1.2", "1.0.5", ["amd64"], installed="1.1.1")
    assert "任何以 1.0.5 为基础的补丁版本" in generic and "服务器当前运行 1.1.1**" not in generic
    assert "服务器当前运行 1.1.1**（基础版本 1.0.5" in exact
    assert "任何以 1.0.5 为基础的补丁版本" not in exact and "<!--" not in exact and "@" not in exact
    assert "@" not in generic and "<!--" not in generic
