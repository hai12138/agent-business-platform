"""One-command local start of every platform service (stdlib only, mac/Linux/Windows).

Commands: `start` (default), `status` and `stop` (`--force` for SIGKILL / taskkill /F). Everything machine specific lives in a local profile
JSON (see infra/local-acceptance/start-profile.example.json); this file holds no paths or secrets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE = REPO / ".local" / "start-profile.json"
PROFILE_ENV = "ABP_START_PROFILE"
TOP_KEYS = {
    "docker",
    "ca_file",
    "services",
    "log_dir",
    "portal_urls",
    "container_files",
}
CONTAINER_FILE_KEYS = {"container", "source", "target", "after", "restart"}
STOP_WAIT_S = 15.0
SERVICE_KEYS = {"name", "argv", "cwd", "env", "health", "ready_timeout_s"}
ENV_KEYS = {"inherit", "set"}


class ProfileError(Exception):
    pass


@dataclass(frozen=True)
class Service:
    name: str
    argv: tuple[str, ...]
    cwd: Path
    inherit: tuple[tuple[str, str | None], ...]
    set_env: dict[str, str]
    health: tuple[str, ...]
    ready_timeout_s: float


@dataclass(frozen=True)
class ContainerFile:
    container: str
    source: Path
    target: str
    after: tuple[str, ...]
    restart: bool


@dataclass(frozen=True)
class Profile:
    containers: tuple[str, ...]
    ca_file: Path | None
    services: tuple[Service, ...]
    log_dir: Path
    docker_health: tuple[str, ...] = ()
    portal_urls: tuple[str, ...] = field(default=())
    container_files: tuple[ContainerFile, ...] = field(default=())


def _path(value: Any, base: Path, where: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ProfileError(f"{where}: 需要路径字符串")
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _strings(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ProfileError(f"{where}: 需要非空字符串列表")
    return tuple(value)


def load_profile(path: Path) -> Profile:
    if not path.is_file():
        raise ProfileError(
            f"找不到启动配置 {path}。请复制 infra/local-acceptance/start-profile.example.json "
            "到该位置并按本机路径修改，或用 --profile / ABP_START_PROFILE 指定。"
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProfileError(f"无法读取启动配置 {path}: {error}") from None
    if not isinstance(raw, dict):
        raise ProfileError("启动配置必须是 JSON 对象")
    unknown = set(raw) - TOP_KEYS
    if unknown:
        raise ProfileError(f"启动配置含未知字段: {sorted(unknown)}")
    base = path.parent.resolve()
    docker = raw.get("docker", {})
    if not isinstance(docker, dict) or set(docker) - {"containers", "health"}:
        raise ProfileError("docker: 只允许 containers 与 health")
    containers = (
        _strings(docker.get("containers", []), "docker.containers")
        if docker.get("containers")
        else ()
    )
    docker_health = (
        _strings(docker.get("health", []), "docker.health")
        if docker.get("health")
        else ()
    )
    services_raw = raw.get("services")
    if not isinstance(services_raw, list) or not services_raw:
        raise ProfileError("services: 需要非空列表")
    services = []
    for index, item in enumerate(services_raw):
        where = f"services[{index}]"
        if not isinstance(item, dict):
            raise ProfileError(f"{where}: 需要对象")
        if set(item) - SERVICE_KEYS:
            raise ProfileError(f"{where}: 未知字段 {sorted(set(item) - SERVICE_KEYS)}")
        missing = {"name", "argv", "cwd", "env", "health", "ready_timeout_s"} - set(
            item
        )
        if missing:
            raise ProfileError(f"{where}: 缺少字段 {sorted(missing)}")
        env = item["env"]
        if not isinstance(env, dict) or set(env) - ENV_KEYS:
            raise ProfileError(f"{where}.env: 只允许 inherit 与 set")
        inherit: list[tuple[str, str | None]] = []
        for entry in env.get("inherit", []):
            if isinstance(entry, str):
                inherit.append((entry, None))
            elif (
                isinstance(entry, dict)
                and set(entry) <= {"key", "default"}
                and "key" in entry
            ):
                inherit.append((str(entry["key"]), entry.get("default")))
            else:
                raise ProfileError(f"{where}.env.inherit: 需要键名或 {{key, default}}")
        set_env = env.get("set", {})
        if not isinstance(set_env, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in set_env.items()
        ):
            raise ProfileError(f"{where}.env.set: 需要字符串映射")
        timeout = item["ready_timeout_s"]
        if (
            not isinstance(timeout, (int, float))
            or isinstance(timeout, bool)
            or timeout <= 0
        ):
            raise ProfileError(f"{where}.ready_timeout_s: 需要正数")
        argv = list(_strings(item["argv"], f"{where}.argv"))
        argv[0] = (
            str(_path(argv[0], base, f"{where}.argv[0]"))
            if os.sep in argv[0] or "/" in argv[0]
            else argv[0]
        )
        services.append(
            Service(
                name=str(item["name"]),
                argv=tuple(argv),
                cwd=_path(item["cwd"], base, f"{where}.cwd"),
                inherit=tuple(inherit),
                set_env={k: _resolve_value(v, base) for k, v in set_env.items()},
                health=_strings(item["health"], f"{where}.health"),
                ready_timeout_s=float(timeout),
            )
        )
    container_files = []
    for index, item in enumerate(raw.get("container_files", [])):
        where = f"container_files[{index}]"
        if not isinstance(item, dict) or set(item) - CONTAINER_FILE_KEYS:
            raise ProfileError(f"{where}: 只允许 {sorted(CONTAINER_FILE_KEYS)}")
        missing = {"container", "source", "target"} - set(item)
        if missing:
            raise ProfileError(f"{where}: 缺少字段 {sorted(missing)}")
        for key in ("container", "target"):
            if not isinstance(item[key], str) or not item[key]:
                raise ProfileError(f"{where}.{key}: 需要非空字符串")
        restart = item.get("restart", False)
        if not isinstance(restart, bool):
            raise ProfileError(f"{where}.restart: 需要布尔值")
        container_files.append(
            ContainerFile(
                container=item["container"],
                source=_path(item["source"], base, f"{where}.source"),
                target=item["target"],
                after=_strings(item["after"], f"{where}.after")
                if item.get("after")
                else (),
                restart=restart,
            )
        )
    ca = raw.get("ca_file")
    return Profile(
        containers=containers,
        ca_file=_path(ca, base, "ca_file") if ca else None,
        services=tuple(services),
        log_dir=_path(raw.get("log_dir", ".local/run/logs"), base, "log_dir"),
        docker_health=docker_health,
        portal_urls=_strings(raw["portal_urls"], "portal_urls")
        if raw.get("portal_urls")
        else (),
        container_files=tuple(container_files),
    )


def _resolve_value(value: str, base: Path) -> str:
    """`path:` prefixed values are resolved against the profile directory."""
    if value.startswith("path:"):
        return str(_path(value[5:], base, "env.set"))
    return value


def build_env(service: Service, source: dict[str, str]) -> dict[str, str]:
    """Closed environment: exactly the inherited keys (with defaults) plus the explicit ones."""
    env: dict[str, str] = {}
    for key, default in service.inherit:
        if key in source:
            env[key] = source[key]
        elif default is not None:
            env[key] = default
    env.update(service.set_env)
    return env


def _opener(ca_file: Path | None) -> urllib.request.OpenerDirector:
    context = ssl.create_default_context(cafile=str(ca_file) if ca_file else None)
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context)
    )


def url_ok(url: str, ca_file: Path | None, timeout: float = 4.0) -> bool:
    try:
        with _opener(ca_file).open(url, timeout=timeout) as response:
            return bool(response.status == 200)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def port_busy(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def url_port(url: str) -> int:
    parsed = urllib.parse.urlparse(url)
    return parsed.port or (443 if parsed.scheme == "https" else 80)


def popen_options() -> dict[str, Any]:
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200) | getattr(
            subprocess, "DETACHED_PROCESS", 0x8
        )
        return {"creationflags": flags}
    return {"start_new_session": True}


def _tail(path: Path, lines: int = 20) -> str:
    try:
        return "\n".join(
            path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        )
    except OSError:
        return ""


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=120, check=False
    )


def container_state(name: str) -> str:
    result = _docker(
        "inspect",
        "-f",
        "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}",
        name,
    )
    if result.returncode != 0:
        return "missing"
    status, _, health = result.stdout.strip().partition("|")
    return health or status


def start_containers(
    names: tuple[str, ...], deadline_s: float = 180.0
) -> dict[str, str]:
    if not names:
        return {}
    result = _docker("start", *names)
    if result.returncode != 0:
        raise ProfileError(f"docker start 失败: {result.stderr.strip()[:300]}")
    deadline = time.monotonic() + deadline_s
    states: dict[str, str] = {}
    while time.monotonic() < deadline:
        states = {name: container_state(name) for name in names}
        if all(state in ("healthy", "running") for state in states.values()):
            return states
        time.sleep(2)
    raise ProfileError(
        f"容器未就绪: { {k: v for k, v in states.items() if v not in ('healthy', 'running')} }"
    )


def start_service(
    service: Service, profile: Profile, source_env: dict[str, str]
) -> str:
    """Returns 'running' (already healthy), or 'started'; raises on a busy port or failure."""
    if all(url_ok(url, profile.ca_file) for url in service.health):
        return "running"
    busy = [url_port(url) for url in service.health if port_busy(url_port(url))]
    if busy:
        raise ProfileError(
            f"{service.name}: 端口 {sorted(set(busy))} 已被占用但健康检查未通过，未做任何处理。"
            "请先确认占用进程，再手动停止后重试。"
        )
    profile.log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    log_path = profile.log_dir / f"{service.name}-{stamp}.log"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(log_path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as log:
        process = subprocess.Popen(
            list(service.argv),
            cwd=service.cwd,
            env=build_env(service, dict(source_env)),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            **popen_options(),
        )
    write_pid_file(profile, service, process.pid)
    deadline = time.monotonic() + service.ready_timeout_s
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ProfileError(
                f"{service.name}: 进程提前退出（代码 {process.returncode}）。日志 {log_path}:\n"
                + _tail(log_path)
            )
        if all(url_ok(url, profile.ca_file) for url in service.health):
            return "started"
        time.sleep(1)
    raise ProfileError(
        f"{service.name}: 等待就绪超时。日志 {log_path}:\n" + _tail(log_path)
    )


def _file_sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise ProfileError(f"容器文件的来源无法读取 {path}: {error}") from None


def _container_sha256(entry: ContainerFile) -> str | None:
    result = _docker("exec", entry.container, "sha256sum", entry.target)
    if result.returncode != 0 or not result.stdout.split():
        return None
    return result.stdout.split()[0]


def _wait_container(name: str, deadline_s: float = 180.0) -> None:
    deadline = time.monotonic() + deadline_s
    state = "missing"
    while time.monotonic() < deadline:
        state = container_state(name)
        if state in ("healthy", "running"):
            return
        time.sleep(2)
    raise ProfileError(f"容器重启后未就绪: {name} ({state})")


def sync_container_files(
    entries: tuple[ContainerFile, ...], apply: bool
) -> dict[str, str]:
    """Keep configured host files (for example the CA bundle) installed in their containers."""
    results: dict[str, str] = {}
    for entry in entries:
        key = f"docker-file:{entry.container}:{entry.target}"
        if _file_sha256(entry.source) == _container_sha256(entry):
            results[key] = "match"
            continue
        if not apply:
            results[key] = "mismatch"
            continue
        print(
            f"容器文件不一致，复制 {entry.source} -> {entry.container}:{entry.target}"
        )
        copied = _docker("cp", str(entry.source), f"{entry.container}:{entry.target}")
        if copied.returncode != 0:
            raise ProfileError(
                f"docker cp 失败 ({entry.container}): {copied.stderr.strip()[:300]}"
            )
        if entry.after:
            print(f"在 {entry.container} 中执行 {' '.join(entry.after)}")
            ran = _docker("exec", entry.container, *entry.after)
            if ran.returncode != 0:
                raise ProfileError(
                    f"{' '.join(entry.after)} 失败 ({entry.container}): "
                    f"{(ran.stderr or ran.stdout).strip()[:300]}"
                )
        if entry.restart:
            print(f"重启容器 {entry.container}")
            restarted = _docker("restart", entry.container)
            if restarted.returncode != 0:
                raise ProfileError(
                    f"docker restart 失败 ({entry.container}): {restarted.stderr.strip()[:300]}"
                )
            _wait_container(entry.container)
        results[key] = "updated"
    return results


def list_processes() -> list[tuple[int, int, str]]:
    """(pid, ppid, exact command line) of every process."""
    if os.name == "nt":
        script = (
            "Get-CimInstance Win32_Process | "
            'ForEach-Object { "$($_.ProcessId)|$($_.ParentProcessId)|$($_.CommandLine)" }'
        )
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout
    else:
        out = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,command="],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        ).stdout
    rows: list[tuple[int, int, str]] = []
    for line in out.splitlines():
        parts = (
            line.replace("|", " ", 2).split(None, 2)
            if os.name == "nt"
            else line.split(None, 2)
        )
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2].strip()))
    return rows


def send_stop(pid: int, force: bool) -> None:
    if os.name == "nt":
        args = ["taskkill", "/PID", str(pid), "/T"] + (["/F"] if force else [])
        subprocess.run(args, capture_output=True, check=False, timeout=60)
        return
    try:
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
    except ProcessLookupError:
        pass


def pid_file(profile: Profile, service: Service) -> Path:
    return profile.log_dir.parent / f"{service.name}.pid"


def write_pid_file(profile: Profile, service: Service, pid: int) -> None:
    path = pid_file(profile, service)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "pid": pid,
        "argv": list(service.argv),
        "cwd": str(service.cwd),
        "started": datetime.now(timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(record), encoding="utf-8")
    path.chmod(0o600)


def find_owned_root(
    profile: Profile, service: Service, processes: list[tuple[int, int, str]]
) -> int | None:
    """A live process that provably is this service: the PID file's PID when its command line is
    exactly the profile argv, else an exact argv match. Never ports, never name patterns."""
    expected = " ".join(service.argv)
    commands = {pid: command for pid, _ppid, command in processes}
    path = pid_file(profile, service)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        pid = int(record["pid"])
        if record.get("argv") == list(service.argv) and commands.get(pid) == expected:
            return pid
    except (OSError, ValueError, KeyError, TypeError):
        pass
    matches = [pid for pid, command in commands.items() if command == expected]
    return matches[0] if len(matches) == 1 else None


def process_tree(root: int, processes: list[tuple[int, int, str]]) -> list[int]:
    """The root and every descendant, children before parents."""
    children: dict[int, list[int]] = {}
    for pid, ppid, _command in processes:
        children.setdefault(ppid, []).append(pid)
    order: list[int] = []
    stack = [root]
    while stack:
        pid = stack.pop()
        order.append(pid)
        stack.extend(children.get(pid, []))
    return list(reversed(order))


def stop_services(
    profile: Profile, force: bool, wait_s: float = STOP_WAIT_S
) -> dict[str, str]:
    results: dict[str, str] = {}
    for service in reversed(profile.services):
        processes = list_processes()
        root = find_owned_root(profile, service, processes)
        if root is None:
            results[service.name] = "stopped"
            pid_file(profile, service).unlink(missing_ok=True)
            continue
        tree = process_tree(root, processes)
        print(f"停止 {service.name}：进程 {tree}")
        for pid in tree:
            send_stop(pid, force)
        deadline = time.monotonic() + (0 if force else wait_s)
        while True:
            alive = [
                pid for pid in tree if pid in {p for p, _pp, _c in list_processes()}
            ]
            if not alive or time.monotonic() >= deadline:
                break
            time.sleep(0.5)
        if alive and force:
            time.sleep(0.5)
            alive = [
                pid for pid in tree if pid in {p for p, _pp, _c in list_processes()}
            ]
        if alive:
            results[service.name] = f"仍在运行 {alive}（可加 --force）"
        else:
            results[service.name] = "stopped"
            pid_file(profile, service).unlink(missing_ok=True)
    return results


def status(profile: Profile) -> dict[str, str]:
    results = {
        service.name: "up"
        if all(url_ok(url, profile.ca_file) for url in service.health)
        else "stopped"
        for service in profile.services
    }
    if profile.container_files:
        results.update(sync_container_files(profile.container_files, apply=False))
    return results


def run_start(profile: Profile, source_env: dict[str, str]) -> dict[str, str]:
    results: dict[str, str] = {}
    for name, state in start_containers(profile.containers).items():
        results[f"docker:{name}"] = state
    results.update(sync_container_files(profile.container_files, apply=True))
    for url in profile.docker_health:
        deadline = time.monotonic() + 120
        while not url_ok(url, profile.ca_file):
            if time.monotonic() > deadline:
                raise ProfileError(f"依赖服务未就绪: {url}")
            time.sleep(2)
    for service in profile.services:
        results[service.name] = start_service(service, profile, source_env)
    return results


LABELS = {
    "up": "运行中",
    "running": "已在运行（跳过）",
    "started": "已启动",
    "stopped": "未运行",
}


def summarize(results: dict[str, str], profile: Profile) -> None:
    print("平台服务状态：")
    for name, state in results.items():
        label = state if name.startswith("docker") else LABELS.get(state, state)
        print(f"  {name}: {label}")
    for url in profile.portal_urls:
        print(f"入口: {url}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", nargs="?", choices=("start", "status", "stop"), default="start"
    )
    parser.add_argument(
        "--force", action="store_true", help="stop: SIGKILL / taskkill /F"
    )
    parser.add_argument(
        "--profile", default=os.environ.get(PROFILE_ENV, str(DEFAULT_PROFILE))
    )
    args = parser.parse_args(argv)
    try:
        profile = load_profile(Path(args.profile))
        if args.command == "stop":
            results = stop_services(profile, args.force)
            summarize(results, profile)
            return 0 if all(state == "stopped" for state in results.values()) else 1
        if args.command == "status":
            results = status(profile)
        else:
            results = run_start(profile, dict(os.environ))
    except ProfileError as error:
        print(f"失败: {error}", file=sys.stderr)
        return 1
    summarize(results, profile)
    return (
        0
        if all(state not in ("stopped", "mismatch") for state in results.values())
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
