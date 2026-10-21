"""Test-only sibling sandbox supervisor; never a production DSH launch path.

macOS cannot nest a different sandbox policy. The disposable PostgreSQL test and
each real DSH process therefore start as separately sandboxed children. Anonymous
pipes carry the original IPC directly; this supervisor never reads their payloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

PG_PROFILE = (
    "(version 1)\n(allow default)\n(deny network*)\n"
    '(allow network-outbound (remote ip "localhost:55432"))\n'
)
DSH_PROFILE = "(version 1)\n(allow default)\n(deny network*)\n"
SLOTS = 3
METADATA_LIMIT = 16384
SPAWN_SECONDS = 10.0
TOTAL_SECONDS = 2100.0


def read_metadata(path: Path) -> dict[str, Any]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("invalid supervisor metadata ownership")
        data = stream.read(METADATA_LIMIT + 1)
    if len(data) > METADATA_LIMIT:
        raise ValueError("supervisor metadata exceeds limit")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise TypeError("invalid supervisor metadata shape")
    return value


def publish(path: Path, value: dict[str, Any]) -> None:
    """Publish a small complete immutable file; never consume a partial write."""
    data = json.dumps(value, separators=(",", ":")).encode()
    if len(data) > METADATA_LIMIT:
        raise ValueError("supervisor metadata exceeds limit")
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.link(temporary, path, follow_symlinks=False)
    temporary.unlink()


def expected_environment(root: Path, python: Path) -> dict[str, str]:
    validation = root / "services/dsh-gateway/model-validation"
    return {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": os.pathsep.join((str(validation), str(root / "apps/api"))),
        "OFFLINE_PYTHON": str(python),
        "OFFLINE_CANONICAL": str(validation / "canonical_hash.py"),
    }


def expected_prefix(
    root: Path, node: Path, bundle: Path, digest: str, python: Path
) -> list[str]:
    validation = root / "services/dsh-gateway/model-validation"
    return [
        "/usr/bin/sandbox-exec",
        "-f",
        str(validation / "deny-network.sb"),
        str(node),
        str(validation / "host-runner.mjs"),
        str(bundle),
        digest,
        str(python),
    ]


def validate_request(
    value: dict[str, Any],
    *,
    slot: int,
    prefix: list[str],
    environment: dict[str, str],
    index_root: Path,
) -> list[str]:
    if (
        set(value) != {"slot", "command", "environment"}
        or type(value["slot"]) is not int
        or value["slot"] != slot
    ):
        raise ValueError("invalid supervisor request shape")
    command = value["command"]
    if (
        not isinstance(command, list)
        or len(command) != len(prefix) + 1
        or command[:-1] != prefix
        or not isinstance(command[-1], str)
        or value["environment"] != environment
    ):
        raise ValueError("unapproved DSH command or environment")
    index = Path(command[-1])
    if (
        not index.is_absolute()
        or index.suffix != ".json"
        or index.resolve() != index
        or not index.is_relative_to(index_root)
        or index.exists()
        or not index.parent.is_dir()
        or str(UUID(index.stem)) != index.stem
    ):
        raise ValueError("unapproved DSH index path")
    return command


class PipeProcess:
    """Popen's small real-pipe/real-status surface used by DSH's existing cleanup."""

    def __init__(self, control: Path, slot: int, descriptors: list[int]) -> None:
        self.control, self.slot = control, slot
        self.stdin: BinaryIO = os.fdopen(descriptors[0], "wb", buffering=0)
        self.stdout: BinaryIO = os.fdopen(descriptors[1], "rb", buffering=0)
        self.stderr = None
        self.returncode: int | None = None
        deadline = time.monotonic() + SPAWN_SECONDS
        try:
            while not (control / f"started-{slot}.json").exists():
                if (control / "rejected.json").exists() or time.monotonic() >= deadline:
                    raise RuntimeError("supervised DSH launch unavailable")
                time.sleep(0.005)
            started = read_metadata(control / f"started-{slot}.json")
            if (
                set(started) != {"pid"}
                or type(started["pid"]) is not int
                or started["pid"] <= 1
            ):
                raise ValueError("invalid supervised DSH process")
            self.pid = started["pid"]
        except BaseException:
            self.stdin.close()
            self.stdout.close()
            raise

    def poll(self) -> int | None:
        path = self.control / f"exited-{self.slot}.json"
        if self.returncode is None and path.exists():
            result = read_metadata(path)
            if set(result) != {"returncode"} or type(result["returncode"]) is not int:
                raise ValueError("invalid supervised DSH exit status")
            self.returncode = result["returncode"]
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        deadline = time.monotonic() + (
            TOTAL_SECONDS if timeout is None else max(0, timeout)
        )
        while True:
            status = self.poll()
            if status is not None:
                return status
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(
                    "supervised-dsh", TOTAL_SECONDS if timeout is None else timeout
                )
            time.sleep(0.005)


class ProxyFactory:
    """Explicit test-plugin seam; all non-DSH subprocesses use original Popen."""

    def __getitem__(self, item: Any) -> Any:
        # Preserve evaluated Popen[bytes] annotations while this test seam is installed.
        return self.original[item]

    def __init__(self, control: Path, original: Any) -> None:
        self.control, self.original = control, original
        info = control.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("private supervisor directory required")
        settings = read_metadata(control / "session.json")
        if set(settings) != {"descriptors", "prefix", "environment", "index_root"}:
            raise ValueError("invalid supervisor session")
        pairs = settings["descriptors"]
        if (
            not isinstance(pairs, list)
            or len(pairs) != SLOTS
            or any(not isinstance(pair, list) or len(pair) != 2 for pair in pairs)
        ):
            raise ValueError("invalid supervisor pipe inventory")
        descriptors = [descriptor for pair in pairs for descriptor in pair]
        if (
            any(type(fd) is not int or fd < 3 for fd in descriptors)
            or len(set(descriptors)) != SLOTS * 2
            or any(not stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in descriptors)
        ):
            raise ValueError("supervisor requires distinct inherited anonymous pipes")
        self.settings = settings
        self.available = list(settings["descriptors"])
        self.used = 0

    def __call__(self, command: Any, *args: Any, **kwargs: Any) -> Any:
        if (
            not isinstance(command, list)
            or not command
            or command[0] != "/usr/bin/sandbox-exec"
        ):
            return self.original(command, *args, **kwargs)
        if (
            args
            or self.used >= SLOTS
            or set(kwargs) != {"stdin", "stdout", "stderr", "env", "start_new_session"}
            or (
                kwargs["stdin"] != subprocess.PIPE
                or kwargs["stdout"] != subprocess.PIPE
                or kwargs["stderr"] != subprocess.DEVNULL
                or kwargs["start_new_session"] is not True
            )
        ):
            raise ValueError("unapproved supervised Popen options")
        slot = self.used
        request = {"slot": slot, "command": command, "environment": kwargs["env"]}
        validate_request(
            request,
            slot=slot,
            prefix=self.settings["prefix"],
            environment=self.settings["environment"],
            index_root=Path(self.settings["index_root"]),
        )
        self.used += 1
        descriptors = self.available[slot]
        self.available[slot] = []
        try:
            publish(self.control / f"request-{slot}.json", request)
        except BaseException:
            for descriptor in descriptors:
                os.close(descriptor)
            raise
        return PipeProcess(self.control, slot, descriptors)

    def close(self) -> None:
        for pair in self.available:
            for descriptor in pair:
                os.close(descriptor)


def terminate_owned(child: subprocess.Popen[bytes]) -> None:
    if child.poll() is not None:
        return
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait(timeout=3)


def prepare_database(
    owned_target: Path | None, profile: Path | None, control: Path,
) -> tuple[str, Path, dict[str, str]]:
    if owned_target is None:
        if profile is None or not profile.is_absolute() or profile.read_text() != PG_PROFILE:
            raise ValueError("unexpected network sandbox profile")
        dsn = os.environ.get("S1_TEST_DATABASE_URL", "")
        if dsn != "postgresql://s1_identity_test@127.0.0.1:55432/s1_identity_test":
            raise ValueError("explicit isolated test database required")
        return dsn, profile, {}
    if profile is not None or "S1_TEST_DATABASE_URL" in os.environ:
        raise ValueError("owned target forbids external profile or database selection")
    from tools.analyst_owned_postgres import load_owned_postgres, write_owned_postgres

    target = load_owned_postgres(owned_target)
    proof, selected = control / "owned-target.json", control / "postgres.sb"
    write_owned_postgres(proof, target)
    descriptor = os.open(selected, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as output:
        output.write(PG_PROFILE.replace("localhost:55432", f"127.0.0.1:{target.port}"))
    return target.dsn, selected, {"ANALYST_CORE_OWNED_PROOF": str(proof)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "node", "bundle", "evidence", "python"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--owned-target", type=Path)
    parser.add_argument("--bundle-sha256", required=True)
    args = parser.parse_args()
    if sys.platform != "darwin":
        raise ValueError("this supervisor requires Darwin")
    if not all(
        getattr(args, name).is_absolute()
        for name in ("root", "node", "bundle", "evidence", "python")
    ):
        raise ValueError("explicit absolute test paths required")
    if (
        args.root.resolve() != args.root
        or args.evidence.exists()
        or args.evidence.parent.resolve() != args.evidence.parent
    ):
        raise ValueError("canonical root and new evidence required")
    validation = args.root / "services/dsh-gateway/model-validation"
    if (validation / "deny-network.sb").read_text() != DSH_PROFILE:
        raise ValueError("unexpected network sandbox profile")
    if hashlib.sha256(args.bundle.read_bytes()).hexdigest() != args.bundle_sha256:
        raise ValueError("DSH bundle pin mismatch")
    control = args.evidence.with_name(args.evidence.name + "-supervisor")
    control.mkdir(mode=0o700, parents=False, exist_ok=False)
    sys.path.insert(0, str(args.root))
    dsn, profile, database_environment = prepare_database(args.owned_target, args.profile, control)
    prefix = expected_prefix(
        args.root, args.node, args.bundle, args.bundle_sha256, args.python
    )
    environment = expected_environment(args.root, args.python)
    index_root = control / "pytest"
    host_ends: list[list[int]] = []
    child_ends: list[list[int]] = []
    owned: dict[int, subprocess.Popen[bytes]] = {}
    recorded: set[int] = set()
    driver: subprocess.Popen[bytes] | None = None
    try:
        for _ in range(SLOTS):
            child_input, host_input = os.pipe()
            host_output, child_output = os.pipe()
            host_ends.append([host_input, host_output])
            child_ends.append([child_input, child_output])
        publish(
            control / "session.json",
            {
                "descriptors": host_ends,
                "prefix": prefix,
                "environment": environment,
                "index_root": str(index_root),
            },
        )
        driver = subprocess.Popen(
            [
                "/usr/bin/sandbox-exec",
                "-f",
                str(profile),
                str(args.python),
                "-B",
                str(args.root / "tools/analyst_core_offline.py"),
                "--root",
                str(args.root),
                "--node",
                str(args.node),
                "--bundle",
                str(args.bundle),
                "--bundle-sha256",
                args.bundle_sha256,
                "--evidence",
                str(args.evidence),
                "--supervisor-control",
                str(control),
            ],
            cwd=args.root,
            env={
                "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "S1_TEST_DATABASE_URL": dsn,
                **database_environment,
            },
            pass_fds=tuple(fd for pair in host_ends for fd in pair),
            start_new_session=True,
        )
        for pair in host_ends:
            for descriptor in pair:
                os.close(descriptor)
        host_ends.clear()
        deadline = time.monotonic() + TOTAL_SECONDS
        while driver.poll() is None:
            if time.monotonic() >= deadline:
                raise TimeoutError("offline supervisor deadline exceeded")
            for slot in range(SLOTS):
                request = control / f"request-{slot}.json"
                if slot not in owned and request.exists():
                    if slot != len(owned) or any(
                        child.poll() is None for child in owned.values()
                    ):
                        raise ValueError("DSH slots must execute sequentially once")
                    command = validate_request(
                        read_metadata(request),
                        slot=slot,
                        prefix=prefix,
                        environment=environment,
                        index_root=index_root,
                    )
                    if (
                        hashlib.sha256(args.bundle.read_bytes()).hexdigest()
                        != args.bundle_sha256
                        or (validation / "deny-network.sb").read_text() != DSH_PROFILE
                    ):
                        raise ValueError("DSH artifact changed before launch")
                    owned[slot] = subprocess.Popen(
                        command,
                        stdin=child_ends[slot][0],
                        stdout=child_ends[slot][1],
                        stderr=subprocess.DEVNULL,
                        env=environment,
                        start_new_session=True,
                    )
                    for descriptor in child_ends[slot]:
                        os.close(descriptor)
                    child_ends[slot] = []
                    publish(control / f"started-{slot}.json", {"pid": owned[slot].pid})
                if slot in owned and slot not in recorded:
                    status = owned[slot].poll()
                    if status is not None:
                        publish(control / f"exited-{slot}.json", {"returncode": status})
                        recorded.add(slot)
            time.sleep(0.005)
        result = driver.wait(timeout=3)
        if result == 0 and (
            len(owned) != SLOTS
            or recorded != set(range(SLOTS))
            or any(child.returncode != 0 for child in owned.values())
        ):
            raise ValueError("full three-dispatch combined test did not complete")
        publish(
            control / "result.json",
            {
                "driver_returncode": result,
                "dsh_processes": len(owned),
                "all_dsh_natural_exit": len(recorded) == SLOTS
                and all(child.returncode == 0 for child in owned.values()),
            },
        )
        return result
    except BaseException:
        publish(control / "rejected.json", {"code": "supervisor_failed"})
        raise
    finally:
        cleanup_failed = False
        for child in ([driver] if driver is not None else []) + list(owned.values()):
            try:
                terminate_owned(child)
            except (OSError, subprocess.TimeoutExpired):
                cleanup_failed = True
        for pair in host_ends + child_ends:
            for descriptor in pair:
                try:
                    os.close(descriptor)
                except OSError:
                    cleanup_failed = True
        if cleanup_failed:
            raise RuntimeError("supervisor child cleanup unproven")


if __name__ == "__main__":
    raise SystemExit(main())
