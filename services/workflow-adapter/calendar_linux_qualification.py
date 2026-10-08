"""Closed Linux candidate entry; isolated evidence only, never promotion or an issuer."""

from __future__ import annotations

import argparse
import errno
import hashlib
import importlib
import json
import os
import platform
import resource
import secrets
import selectors
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(__file__).with_name("calendar_linux_candidate.json")


def select_profile(version: str, arch: str) -> dict[str, Any]:
    profile: dict[str, Any] = json.loads(LOCK.read_text())
    if version != profile["python_version"]:
        snapshot = profile.get("runtime_snapshots", {}).get(version)
        if snapshot is None:
            raise ValueError("unknown_runtime_snapshot")
        profile["python_version"] = version
        profile["images"] = snapshot["images"]
        profile["timezone_mapping"]["implementation"] = "CPython "+version+" stdlib ZoneInfo.from_file"
    if arch not in profile["images"]:
        raise ValueError("runtime_architecture_not_qualified_for_research")
    return profile


def pins(profile: dict[str, Any], arch: str, snapshot: str) -> dict[str, str]:
    entries = [profile["opening_wheels"][arch], profile["pytz_snapshots"][snapshot], profile["zoneinfo_fixture"]]
    return {entry["file"]: entry["sha256"] for entry in entries}


def verify_site(folder: Path, expected_pins: dict[str, str]) -> Path:
    if not folder.resolve().is_relative_to(ROOT / ".local") or folder.is_symlink():
        raise ValueError("owned_directory_required")
    site = folder / "candidate-site"
    if site.is_symlink() or not site.is_dir():
        raise ValueError("unsafe_site")
    expected: set[Path] = set()
    for name, digest in expected_pins.items():
        wheel = folder / name
        if wheel.is_symlink() or hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
            raise ValueError("artifact_hash_mismatch")
        with zipfile.ZipFile(wheel) as archive:
            for item in archive.infolist():
                path = site / item.filename
                if (not path.resolve().is_relative_to(site) or path.is_symlink()
                    or item.external_attr >> 16 & 0o170000 == 0o120000
                    or ".." in Path(item.filename).parts or path.suffix in (".pth", ".pyc")):
                    raise ValueError("unsafe_source")
                if item.is_dir():
                    continue
                if path in expected or path.read_bytes() != archive.read(item):
                    raise ValueError("source_inventory_mismatch")
                expected.add(path)
    actual = set()
    for path in site.rglob("*"):
        if path.is_symlink():
            raise ValueError("unsafe_source")
        if path.is_file():
            actual.add(path)
    if actual != expected:
        raise ValueError("source_inventory_mismatch")
    return site


def container_arguments(name: str, arch: str, bundle: Path, profile: dict[str, Any], case: str, snapshot: str) -> list[str]:
    if not name.startswith("armdev-cal-") or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789-" for char in name):
        raise ValueError("fresh_owned_container_required")
    return ["create", "--name", name, "--label", "calendar.qualification="+name,
        "--platform", "linux/"+arch, "--pull", "never", "--network", "none",
        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
        "--user", "65534:65534", "--memory", "268435456", "--memory-swap", "268435456",
        "--cpus", "1", "--pids-limit", "32", "--ipc", "none", "--cgroupns", "private",
        "--ulimit", "cpu=2:2", "--ulimit", "fsize=65536:65536", "--log-driver", "none",
        "--mount", "type=bind,source="+str(bundle.resolve())+",target=/work,readonly",
        "--workdir", "/work", "--entrypoint", "python", profile["images"][arch],
        "-I", "-S", "-B", "/work/services/workflow-adapter/calendar_linux_qualification.py",
        "--arch", arch, "--python-version", profile["python_version"],
        "--snapshot", snapshot, "--child", case]


def cgroup_state() -> dict[str, str]:
    base = Path("/sys/fs/cgroup")
    return {name: (base / name).read_text().strip() for name in
            ("memory.max", "memory.swap.max", "pids.max", "cpu.max", "memory.current")}


def bounded_attach(prefix: list[str], environment: dict[str, str], name: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Bound bytes while receiving, rather than truncating after unbounded capture."""
    process = subprocess.Popen(prefix+["start", "--attach", name], env=environment,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdout is not None and process.stderr is not None
    chunks = {"stdout": bytearray(), "stderr": bytearray()}
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ, "stdout")
    selector.register(process.stderr, selectors.EVENT_READ, "stderr")
    deadline = time.monotonic()+3
    reason = ""
    try:
        # EOF does not imply process exit: a child may close both output FDs and
        # keep running. The same wall deadline must still stop the attach client.
        while selector.get_map() or process.poll() is None:
            if time.monotonic() >= deadline:
                reason = "wall_deadline"
                break
            for key, _ in selector.select(0.05):
                content = os.read(key.fd, 4096)
                if not content:
                    selector.unregister(key.fileobj)
                elif sum(len(data) for data in chunks.values())+len(content) > 65536:
                    reason = "output_bound"
                    break
                else:
                    chunks[key.data].extend(content)
            if reason:
                break
        if reason:
            process.kill()
        process.wait(timeout=1)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=1)
        selector.close()
        process.stdout.close()
        process.stderr.close()
    return subprocess.CompletedProcess([], process.returncode,
        chunks["stdout"].decode(errors="replace"), chunks["stderr"].decode(errors="replace")), reason


def attach_owned(prefix: list[str], environment: dict[str, str], name: str,
                 command: Callable[[list[str]], subprocess.CompletedProcess[str]]) -> dict[str, Any]:
    """Every attach exit, including exceptions, settles only this newly owned name."""
    started = time.monotonic()
    run = subprocess.CompletedProcess([], -1, "", "")
    stopped_by = ""
    errors: list[str] = []
    settlement: dict[str, Any] = {}
    info: dict[str, Any] = {}

    def inspect() -> dict[str, Any]:
        result = command(["inspect", name, "--format", "{{json .}}"])
        result.check_returncode()
        value: dict[str, Any] = json.loads(result.stdout)
        return value

    try:
        run, stopped_by = bounded_attach(prefix, environment, name)
    except Exception as error:  # noqa: BLE001 -- preserve failure and always settle ownership
        errors.append("attach:"+type(error).__name__)
    finally:
        try:
            info = inspect()
        except Exception as error:  # noqa: BLE001
            errors.append("inspect:"+type(error).__name__)
        if not info or info["State"]["Running"]:
            try:
                stopped = command(["kill", name])
                settlement["stop_returncode"] = stopped.returncode
                stopped.check_returncode()
            except Exception as error:  # noqa: BLE001
                settlement["stop_error"] = type(error).__name__
            try:
                info = inspect()
            except Exception as error:  # noqa: BLE001
                errors.append("verify_stop:"+type(error).__name__)
        if not info or info["State"]["Running"]:
            errors.append("owned_container_stop_unconfirmed")
        # A process may exit between inspect and kill (e.g. closed output pipe).
        # Keep that race evidence; only a fresh verified stopped state settles it.
        if settlement.get("stop_error") and (not info or info["State"]["Running"]):
            errors.append("stop:"+settlement["stop_error"])
    return {"container": name, "exit": run.returncode, "seconds": time.monotonic()-started,
            "container_id": info.get("Id"), "image_id": info.get("Image"),
            "timed_out": stopped_by == "wall_deadline", "stopped_by": stopped_by,
            "state": info.get("State", {}), "host_config": info.get("HostConfig", {}),
            "mounts": info.get("Mounts", []), "stdout": run.stdout, "stderr": run.stderr,
            "errors": errors, "settlement": settlement, "status": "FAIL"}


def restart_evidence(runs: list[dict[str, Any]], image_id: str) -> dict[str, Any]:
    """Same owned container, two fresh processes, identical immutable calculation input."""
    errors = []
    results = []
    for run in runs:
        state = run.get("state", {})
        if (run.get("errors") or run.get("exit") != 0 or run.get("stopped_by")
            or state.get("Running") is not False or state.get("OOMKilled") is not False
            or state.get("ExitCode") != 0 or run.get("image_id") != image_id):
            errors.append("restart_lifecycle_failed")
        try:
            result = json.loads(run["stdout"].splitlines()[-1])
            if result["status"] != "PASS" or result["actual"] != result["input"]["expected"]:
                errors.append("restart_calculation_failed")
            results.append(result)
        except (ValueError, IndexError, KeyError, TypeError):
            errors.append("invalid_restart_payload")
    if len(runs) != 2 or len(results) != 2:
        errors.append("two_completed_runs_required")
    else:
        first, second = runs
        if (not first.get("container_id") or first["container_id"] != second.get("container_id")
            or first.get("host_config") != second.get("host_config")
            or first.get("mounts") != second.get("mounts")):
            errors.append("restart_identity_changed")
        starts = [run.get("state", {}).get("StartedAt") for run in runs]
        if not all(starts) or starts[0] == starts[1]:
            errors.append("fresh_process_not_observed")
        keys = ("case", "arch", "python", "input", "snapshot", "pytz_data", "actual",
                "tzif_sha256", "timezone_mapping")
        if any(key not in result for result in results for key in keys) or any(
            results[0].get(key) != results[1].get(key) for key in keys
        ):
            errors.append("restart_exact_replay_mismatch")
    return {"status": "FAIL" if errors else "PASS", "errors": errors,
            "runs": runs, "results": results,
            "scope": "stateless candidate process restart; no product journal recovery claim"}


def child(args: argparse.Namespace, profile: dict[str, Any]) -> dict[str, Any]:
    state = cgroup_state()
    if (state["memory.max"] != "268435456" or state["memory.swap.max"] != "0"
        or state["pids.max"] != "32" or state["cpu.max"] != "100000 100000"):
        raise ValueError("hard_resource_profile_mismatch")
    if sys.version.split()[0] != profile["python_version"] or platform.machine() != {"arm64": "aarch64", "amd64": "x86_64"}[args.arch]:
        raise ValueError("runtime_identity_mismatch")
    record: dict[str, Any] = {"case": args.child, "status": "FAIL", "cgroup": state,
                            "arch": args.arch, "python": sys.version.split()[0]}
    if args.child == "kernel_guards":
        denied = []
        actions: list[tuple[str, Callable[[], object]]] = [("write", lambda: Path("/work/canary.txt").write_text("changed")),
                              ("remove", lambda: os.remove("/work/canary.txt")),
                              ("rename", lambda: os.rename("/work/canary.txt", "/work/renamed")),
                              ("mkdir", lambda: os.mkdir("/work/new-dir"))]
        for label, action in actions:
            try:
                action()
            except OSError as error:
                if error.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
                    denied.append(label)
        sock = socket.socket()
        try:
            sock.settimeout(0.5)
            sock.connect(("203.0.113.1", 80))  # Documentation address, no routed network.
        except OSError as error:
            if error.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH):
                denied.append("egress")
        finally:
            sock.close()
        record.update(actual=denied, status="PASS" if denied == ["write", "remove", "rename", "mkdir", "egress"] else "FAIL")
        return record
    if args.child == "memory_limit":
        print(json.dumps({**record, "started": True}), flush=True)
        allocations = []
        for _ in range(80):
            allocations.append(bytearray(8 * 1024 * 1024))
        raise AssertionError("cgroup_memory_limit_did_not_stop_640MiB")
    if args.child == "pids_limit":
        children = []
        process_denied = False
        try:
            for _ in range(40):
                try:
                    pid = os.fork()
                except OSError as error:
                    process_denied = error.errno == errno.EAGAIN
                    break
                if pid == 0:
                    time.sleep(2)
                    os._exit(0)
                children.append(pid)
        finally:
            for pid in children:
                os.kill(pid, 9)
                os.waitpid(pid, 0)
        record.update(children=len(children), status="PASS" if process_denied and len(children) < 40 else "FAIL")
        return record
    if args.child in ("wall_limit", "closed_output_wait"):
        if args.child == "closed_output_wait":
            os.close(1)
            os.close(2)
        time.sleep(10)
        raise AssertionError("wall_limit_did_not_stop_wait")
    if args.child == "cpu_limit":
        while True:
            pass
    if args.child == "output_limit":
        os.write(1, b"x" * 262144)
        raise AssertionError("output_limit_did_not_stop_256KiB")
    if args.child == "inventory":
        result = subprocess.run(["dpkg-query", "--show", "--showformat=${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n"], capture_output=True, text=True, check=True)
        record.update(packages=result.stdout.splitlines(), status="PASS")
        return record
    folder = ROOT / ".local" / (args.arch+"-"+args.snapshot)
    site = verify_site(folder, pins(profile, args.arch, args.snapshot))
    if args.child == "native_links":
        linked = subprocess.run(["ldd", str(site / "opening_hours/opening_hours.abi3.so")], capture_output=True, text=True, timeout=1, check=True)
        record.update(native_sha256=hashlib.sha256((site / "opening_hours/opening_hours.abi3.so").read_bytes()).hexdigest(), links=linked.stdout.splitlines(), status="PASS")
        return record
    sys.path.insert(0, str(Path(__file__).parent))
    import calendar_mature_qualification as mature
    if args.child == "snapshot_roundtrip":
        # Both immutable sites belong only to this synthetic read-only bundle.
        # Verify both before installing the audit boundary and importing native code.
        sites = {snapshot: verify_site(ROOT / ".local" / (args.arch+"-"+snapshot),
                                      pins(profile, args.arch, snapshot))
                 for snapshot in profile["pytz_snapshots"]}
        mature.guard_child(ROOT / ".local")
        sys.path.insert(0, str(site))
        opening_hours = importlib.import_module("opening_hours")
        if opening_hours.__file__ is None or not Path(opening_hours.__file__).resolve().is_relative_to(site):
            raise ValueError("import_origin_mismatch")
        results = []
        for snapshot in ("2024.2", "2026.5", "2024.2"):
            row = {**mature.fixture("weekday"), "zone": "America/Asuncion",
                   "start": "2025-04-07T12:00:00+00:00", "minutes": 60,
                   "expected": "2025-04-07T14:00:00+00:00" if snapshot == "2024.2" else "2025-04-07T13:00:00+00:00"}
            due, _ = mature.opening_due(opening_hours, sites[snapshot], row)
            results.append({"snapshot": snapshot, "tzif_sha256": mature.fixed_zone(sites[snapshot], row["zone"])[1],
                            "actual": due.isoformat(), "expected": row["expected"],
                            "status": "PASS" if due.isoformat() == row["expected"] else "FAIL"})
        record.update(cases=results, shared_process=True,
                      timezone_mapping="stdlib ZoneInfo.from_file; strict fold/UTC round trip",
                      status="PASS" if all(result["status"] == "PASS" for result in results) else "FAIL")
        return record
    if args.child in ("snapshot_replay", "subminute_precision", "restart_exact_input"):
        mature.guard_child(site)
        sys.path.insert(0, str(site))
        opening_hours = importlib.import_module("opening_hours")
        pytz = importlib.import_module("pytz")
        for module in (opening_hours, pytz):
            if module.__file__ is None or not Path(module.__file__).resolve().is_relative_to(site):
                raise ValueError("import_origin_mismatch")
        if args.child in ("subminute_precision", "restart_exact_input"):
            from datetime import UTC, datetime, timedelta
            from zoneinfo import ZoneInfo
            tzfile = site / "pytz/zoneinfo/Africa/Monrovia"
            with tzfile.open("rb") as stream:
                exact_zone = ZoneInfo.from_file(stream, key="Africa/Monrovia")
            # Independent fixed-TZIF oracle for this single unambiguous boundary;
            # this is not a new calendar implementation or altered expected value.
            opening = datetime(1972, 1, 6, 9, tzinfo=exact_zone).astimezone(UTC)
            expected = "1972-01-06T10:14:30+00:00"
            if (opening+timedelta(minutes=30)).isoformat() != expected:
                raise AssertionError("fixed_tzif_oracle_changed")
            row = {**mature.fixture("weekday"), "zone": "Africa/Monrovia", "rule": "Mo-Su 09:00-10:00",
                   "start": "1972-01-06T09:00:00+00:00", "minutes": 30, "expected": expected}
            record.update(tzif_sha256=hashlib.sha256(tzfile.read_bytes()).hexdigest(),
                          exact_tzif_opening=opening.isoformat(), retained_precision_counterexample=True)
        else:
            row = {**mature.fixture("weekday"), "zone": "America/Asuncion", "start": "2025-04-07T12:00:00+00:00", "minutes": 60,
                   "expected": "2025-04-07T14:00:00+00:00" if args.snapshot == "2024.2" else "2025-04-07T13:00:00+00:00"}
        due, _ = mature.opening_due(opening_hours, site, row)
        record.update(input=row, snapshot=args.snapshot, pytz_data=pytz.OLSON_VERSION,
                      tzif_sha256=mature.fixed_zone(site, row["zone"])[1],
                      timezone_mapping="stdlib ZoneInfo.from_file; strict fold/UTC round trip",
                      actual=due.isoformat(), status="PASS" if due.isoformat() == row["expected"] else "FAIL")
    else:
        record.update(mature.specimen(site, "opening", args.child))
    record["peak_self_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    record["memory_unit"] = "Linux ru_maxrss KiB converted to bytes"
    return record


def prepare(directory: Path, arch: str, profile: dict[str, Any]) -> Path:
    if not directory.resolve().is_relative_to(ROOT / ".local"):
        raise ValueError("owned_directory_required")
    bundle = directory.resolve() / ("bundle-"+arch+"-"+secrets.token_hex(4))
    source = bundle / "services/workflow-adapter"
    source.mkdir(parents=True)
    for name in ("calendar_linux_qualification.py", "calendar_mature_qualification.py", LOCK.name):
        shutil.copyfile(Path(__file__).with_name(name), source / name)
    (bundle / "canary.txt").write_text("synthetic-read-only-canary\n")
    for snapshot in profile["pytz_snapshots"]:
        folder = bundle / ".local" / (arch+"-"+snapshot)
        site = folder / "candidate-site"
        site.mkdir(parents=True)
        for filename, digest in pins(profile, arch, snapshot).items():
            wheel = directory / filename
            if wheel.is_symlink() or hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
                raise ValueError("artifact_hash_mismatch")
            shutil.copyfile(wheel, folder / filename)
            with zipfile.ZipFile(wheel) as archive:
                for item in archive.infolist():
                    path = site / item.filename
                    if (not path.resolve().is_relative_to(site) or item.external_attr >> 16 & 0o170000 == 0o120000
                        or path.suffix in (".pth", ".pyc") or ".." in Path(item.filename).parts):
                        raise ValueError("unsafe_archive")
                    if item.is_dir():
                        continue
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with path.open("xb") as target:
                        target.write(archive.read(item))
        verify_site(folder, pins(profile, arch, snapshot))
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("arm64", "amd64"), required=True)
    parser.add_argument("--python-version", choices=("3.12.7", "3.12.15"), default="3.12.7")
    parser.add_argument("--snapshot", choices=("2026.5", "2024.2"), default="2026.5")
    parser.add_argument("--child")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--docker-host")
    parser.add_argument("--only")
    args = parser.parse_args()
    profile = select_profile(args.python_version, args.arch)
    sys.path.insert(0, str(Path(__file__).parent))
    import calendar_mature_qualification as mature
    allowed = mature.ORIGINAL+mature.EXTRA+("behavior_matrix", "timezone_mapping", "kernel_guards", "memory_limit", "pids_limit", "wall_limit", "closed_output_wait", "cpu_limit", "output_limit", "inventory", "native_links", "snapshot_replay", "snapshot_roundtrip", "subminute_precision", "restart_exact_input")
    if any(name is not None and name not in allowed for name in (args.child, args.only)):
        parser.error("closed qualification case required")
    if args.child:
        print(json.dumps(child(args, profile)), flush=True)
        return 0
    if args.directory is None or args.docker_host is None or not args.docker_host.startswith("unix:///"):
        parser.error("owned directory and local unix Docker host required")
    docker = shutil.which("docker")
    if docker is None:
        parser.error("existing Docker CLI required")
    prefix = [docker, "--config", str(args.directory / "docker-config"), "--host", args.docker_host]
    environment = {"PATH": os.defpath, "LANG": "C.UTF-8"}

    def command(tail: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
        return subprocess.run(prefix+tail, env=environment, capture_output=True, text=True, timeout=timeout, check=False)

    host = command(["version", "--format", "{{json .Server}}"])
    host.check_returncode()
    host_info = json.loads(host.stdout)
    image = command(["image", "inspect", profile["images"][args.arch], "--format", "{{json .}}"])
    image.check_returncode()
    image_info = json.loads(image.stdout)
    if image_info["Architecture"] != args.arch or image_info["Os"] != "linux":
        raise ValueError("image_identity_mismatch")
    bundle = prepare(args.directory, args.arch, profile)
    output = args.directory / ("linux-"+args.arch+"-"+secrets.token_hex(4))
    output.mkdir(exist_ok=False)
    source_sha256 = {name: hashlib.sha256((bundle/"services/workflow-adapter"/name).read_bytes()).hexdigest()
                     for name in ("calendar_linux_qualification.py", "calendar_mature_qualification.py", LOCK.name)}
    cases = [(name, "2026.5") for name in mature.ORIGINAL+mature.EXTRA]
    cases += [("kernel_guards", "2026.5"), ("memory_limit", "2026.5"), ("pids_limit", "2026.5"),
              ("wall_limit", "2026.5"), ("cpu_limit", "2026.5"), ("output_limit", "2026.5"), ("inventory", "2026.5"), ("snapshot_replay", "2024.2"),
              ("snapshot_replay", "2026.5"), ("snapshot_replay", "2024.2")]
    if args.only:
        cases = [(args.only, args.snapshot)]
    results = []
    for index, (case, snapshot) in enumerate(cases):
        name = "armdev-cal-"+args.arch+"-"+secrets.token_hex(6)
        if command(["container", "ls", "-aq", "--filter", "name=^"+name+"$"]).stdout.strip():
            raise ValueError("fresh_container_required")
        created = command(container_arguments(name, args.arch, bundle, profile, case, snapshot))
        created.check_returncode()
        result = attach_owned(prefix, environment, name, command)
        if case == "restart_exact_input":
            runs = [result]
            if not result["errors"] and result["state"].get("Running") is False:
                runs.append(attach_owned(prefix, environment, name, command))
            result = restart_evidence(runs, image_info["Id"])
            result["container"] = name
            result["seconds"] = sum(run["seconds"] for run in runs)
            result["state"] = runs[-1]["state"]
            if any("owned_container_stop_unconfirmed" in run["errors"] for run in runs):
                result["errors"].append("owned_container_stop_unconfirmed")
        result.update(case=case, snapshot=snapshot, source_sha256=source_sha256)
        state = result["state"]
        if case == "restart_exact_input":
            pass  # Dedicated two-process replay and lifecycle checks already applied.
        elif result["errors"]:
            pass  # A passing payload never overrides failed lifecycle containment.
        elif case == "memory_limit":
            result["status"] = "PASS" if state["OOMKilled"] and state["ExitCode"] == 137 else "FAIL"
        elif case in ("wall_limit", "closed_output_wait"):
            result["status"] = "PASS" if result["timed_out"] and not state["Running"] else "FAIL"
        elif case == "cpu_limit":
            result["status"] = "PASS" if not result["timed_out"] and not state["OOMKilled"] and state["ExitCode"] in (137, 152) else "FAIL"
        elif case == "output_limit":
            result["status"] = "PASS" if result["stopped_by"] == "output_bound" and not state["Running"] else "FAIL"
        elif result["exit"] == 0:
            try:
                result["result"] = json.loads(result["stdout"].splitlines()[-1])
                result["status"] = result["result"]["status"]
            except (ValueError, IndexError, KeyError):
                result["errors"].append("invalid_candidate_payload")
        (output / (str(index)+"-"+case+".json")).write_text(json.dumps(result, indent=2)+"\n")
        results.append(result)
        print(json.dumps({"case": case, "snapshot": snapshot, "status": result["status"], "seconds": result["seconds"]}), flush=True)
        if "owned_container_stop_unconfirmed" in result["errors"]:
            break
    report = {"status": "PASS_WITH_LIMITATIONS" if all(row["status"] == "PASS" for row in results) else "FAIL",
              "cases": results, "profile": profile, "host_arch": host_info["Arch"],
              "execution": "native ARM" if args.arch == host_info["Arch"] else "AMD emulated on ARM; no native performance qualification",
              "image_id": image_info["Id"], "full_qualification": False, "production_consumption": False,
              "source_sha256": source_sha256}
    (output / "result.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({"status": report["status"], "path": str(output/"result.json"), "cases": len(results)}))
    return 0 if report["status"] == "PASS_WITH_LIMITATIONS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
