"""Start the project's FastMCP servers over HTTP, in the background or the foreground.

Run: uv run oc-serve COMMAND ...      (or ./serve.sh / .\\serve.ps1 from any cwd)

Commands:
  up [NAMES | --all]       start detached servers and wait until each answers a ping
  down [NAMES | --all]     stop servers (process tree). No names = every running one
  status                   name, port, pid, state (up / starting / dead / stopped / external), URL
  logs NAME [-n N] [-f]    show (or follow) a server's log
  fg [NAMES | --all]       run in the foreground with [name]-prefixed output; Ctrl-C stops all
  config claude|opencode   print HTTP config entries for a harness
  run-one NAME             (internal) the child entry point: serve one registry entry over HTTP

The registry is ``serve.toml`` at the repo root (``--registry`` / ``OC_FASTMCP_SERVE_REGISTRY``).
State (pid + log per server) goes to ``.cache/run/`` (``--state-dir`` / ``OC_FASTMCP_SERVE_STATE``).
Children run as ``python -m oc_fastmcp.scripts.serve run-one NAME`` with the registry env merged in,
so ``OC_FASTMCP_*`` variables reach the server (``fastmcp run``/``list`` would drop them).
Works on Windows and POSIX; process handling goes through psutil.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
import tomllib
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parents[3]
REGISTRY_ENV = "OC_FASTMCP_SERVE_REGISTRY"
STATE_ENV = "OC_FASTMCP_SERVE_STATE"
PATH_KEY_SUFFIXES = ("_DIR", "_PATH", "_FILE")
SERVER_KEYS = {"target", "port", "host", "path", "default", "env"}
DEFAULTS_KEYS = {"host", "path"}
WILDCARD_HOSTS = {"0.0.0.0", "::", ""}
IS_WINDOWS = sys.platform == "win32"


class RegistryError(ValueError):
    """The registry file is missing, malformed or a name is unknown."""


# --------------------------------------------------------------------------- registry


@dataclass(frozen=True)
class ServerSpec:
    name: str
    target: str
    port: int
    host: str = "127.0.0.1"
    path: str = "/mcp"
    default: bool = False
    env: tuple[tuple[str, str], ...] = ()

    @property
    def connect_host(self) -> str:
        return "127.0.0.1" if self.host in WILDCARD_HOSTS else self.host

    @property
    def url(self) -> str:
        return f"http://{self.connect_host}:{self.port}{self.path}"


@dataclass(frozen=True)
class Registry:
    path: Path
    servers: dict[str, ServerSpec]

    @property
    def base_dir(self) -> Path:
        return self.path.parent

    def get(self, name: str) -> ServerSpec:
        try:
            return self.servers[name]
        except KeyError:
            known = ", ".join(self.servers) or "(none)"
            raise RegistryError(f"Unknown server {name!r}. Known: {known}") from None

    def select(self, names: list[str], all_: bool = False) -> list[ServerSpec]:
        """Named servers, every server (``all_``), or the ``default = true`` ones."""
        if names:
            return [self.get(n) for n in names]
        if all_:
            return list(self.servers.values())
        chosen = [s for s in self.servers.values() if s.default]
        if not chosen:
            raise RegistryError("No server has `default = true`; name servers or pass --all.")
        return chosen


def resolve_env(env: dict[str, Any], base_dir: Path) -> tuple[tuple[str, str], ...]:
    out = []
    for key, value in env.items():
        value = str(value)
        if key.upper().endswith(PATH_KEY_SUFFIXES) and value and not Path(value).is_absolute():
            value = str((base_dir / value).resolve())
        out.append((key, value))
    return tuple(out)


def load_registry(path: Path | str) -> Registry:
    path = Path(path).resolve()
    if not path.is_file():
        raise RegistryError(f"Registry not found: {path}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise RegistryError(f"{path}: {exc}") from exc

    defaults = data.get("defaults", {})
    if unknown := set(defaults) - DEFAULTS_KEYS:
        raise RegistryError(f"[defaults]: unknown keys {sorted(unknown)}")
    servers_raw = data.get("servers", {})
    if not isinstance(servers_raw, dict) or not servers_raw:
        raise RegistryError(f"{path}: no [servers.NAME] tables")

    servers: dict[str, ServerSpec] = {}
    seen: dict[tuple[str, int], str] = {}
    for name, raw in servers_raw.items():
        where = f"[servers.{name}]"
        if not isinstance(raw, dict):
            raise RegistryError(f"{where}: must be a table")
        if unknown := set(raw) - SERVER_KEYS:
            raise RegistryError(f"{where}: unknown keys {sorted(unknown)}")
        target = raw.get("target")
        if not isinstance(target, str) or not target:
            raise RegistryError(f"{where}: `target` (string) is required")
        port = raw.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise RegistryError(f"{where}: `port` must be an integer 1-65535")
        env = raw.get("env", {})
        if not isinstance(env, dict):
            raise RegistryError(f"{where}: `env` must be a table")
        spec = ServerSpec(
            name=name,
            target=target,
            port=port,
            host=str(raw.get("host", defaults.get("host", "127.0.0.1"))),
            path=str(raw.get("path", defaults.get("path", "/mcp"))),
            default=bool(raw.get("default", False)),
            env=resolve_env(env, path.parent),
        )
        key = (spec.connect_host, spec.port)
        if key in seen:
            raise RegistryError(f"{where}: port {port} is already used by {seen[key]!r}")
        seen[key] = name
        servers[name] = spec
    return Registry(path=path, servers=servers)


def default_registry_path() -> Path:
    return Path(os.environ.get(REGISTRY_ENV) or REPO_ROOT / "serve.toml")


def default_state_dir(registry: Registry) -> Path:
    env = os.environ.get(STATE_ENV)
    return Path(env) if env else registry.base_dir / ".cache" / "run"


# --------------------------------------------------------------------------- targets


def load_target(target: str, base_dir: Path) -> Any:
    """Import ``pkg.mod[:attr]`` or ``path/file.py[:attr]`` and return the server object."""
    ref, attr = target, "mcp"
    left, sep, right = target.rpartition(":")
    if sep and left and right.isidentifier():
        ref, attr = left, right
    if ref.endswith(".py") or "/" in ref or "\\" in ref:
        file = Path(ref)
        if not file.is_absolute():
            file = base_dir / file
        file = file.resolve()
        if not file.is_file():
            raise RegistryError(f"Target file not found: {file}")
        sys.path.insert(0, str(file.parent))  # lab files import their siblings
        mod_name = f"_oc_serve_{file.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, file)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)
    else:
        module = importlib.import_module(ref)
    try:
        return getattr(module, attr)
    except AttributeError:
        raise RegistryError(f"{target!r}: module has no attribute {attr!r}") from None


# --------------------------------------------------------------------------- processes


@dataclass
class State:
    name: str
    pid: int
    create_time: float
    port: int
    url: str
    log: str
    started: str
    mode: str = "background"


def state_file(state_dir: Path, name: str) -> Path:
    return state_dir / f"{name}.json"


def log_file(state_dir: Path, name: str) -> Path:
    return state_dir / f"{name}.log"


def read_state(state_dir: Path, name: str) -> State | None:
    try:
        return State(**json.loads(state_file(state_dir, name).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return None


def write_state(state_dir: Path, state: State) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file(state_dir, state.name).write_text(json.dumps(asdict(state), indent=2), "utf-8")


def remove_state(state_dir: Path, name: str) -> None:
    state_file(state_dir, name).unlink(missing_ok=True)


def known_states(state_dir: Path) -> list[str]:
    """Names with a valid state file (other JSON files in the folder are ignored)."""
    if not state_dir.is_dir():
        return []
    return sorted(p.stem for p in state_dir.glob("*.json") if read_state(state_dir, p.stem))


def child_command(registry: Registry, name: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "oc_fastmcp.scripts.serve",
        "run-one",
        name,
        "--registry",
        str(registry.path),
    ]


def child_env(spec: ServerSpec, base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env.update(dict(spec.env))
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def detach_kwargs() -> dict[str, Any]:
    """Popen kwargs so the child outlives this process (and its console / session)."""
    if IS_WINDOWS:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        # `uv run` puts us in a kill-on-close job; break away so `up` can exit.
        return {"creationflags": flags | subprocess.CREATE_BREAKAWAY_FROM_JOB}
    return {"start_new_session": True}


def _proc(state: State) -> psutil.Process | None:
    try:
        proc = psutil.Process(state.pid)
        if abs(proc.create_time() - state.create_time) > 1.0:
            return None  # PID reused by something else
        if proc.status() == psutil.STATUS_ZOMBIE:
            return None
        return proc
    except psutil.Error:
        return None


def is_alive(state: State) -> bool:
    return _proc(state) is not None


def stop_tree(state: State, timeout: float = 5.0) -> bool:
    """Terminate the process and its children; kill what remains. True if it was running."""
    proc = _proc(state)
    if proc is None:
        return False
    try:
        procs = [proc, *proc.children(recursive=True)]
    except psutil.Error:
        procs = [proc]
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=timeout)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(alive, timeout=timeout)
    return True


def port_free(host: str, port: int) -> bool:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        if not IS_WINDOWS:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


async def _ping(url: str, timeout: float) -> bool:
    """True if an MCP client can connect. (Not ``client.ping()``: on a 2026-07-28 HTTP
    connection the server answers ``ping`` with "Method not found".)"""
    from fastmcp import Client

    try:
        async with asyncio.timeout(timeout):
            async with Client(url, timeout=timeout):
                pass
        return True
    except Exception:  # noqa: BLE001 - any failure means "not answering"
        return False


async def _ping_many(urls: list[str], timeout: float) -> list[bool]:
    return list(await asyncio.gather(*(_ping(u, timeout) for u in urls)))


def ping(url: str, timeout: float = 2.0) -> bool:
    return asyncio.run(_ping(url, timeout))


def ping_many(urls: list[str], timeout: float = 2.0) -> list[bool]:
    return asyncio.run(_ping_many(urls, timeout)) if urls else []


def spawn(spec: ServerSpec, registry: Registry, state_dir: Path) -> State:
    state_dir.mkdir(parents=True, exist_ok=True)
    log = log_file(state_dir, spec.name)
    cmd = child_command(registry, spec.name)
    env = child_env(spec)
    with open(log, "wb") as out:
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=registry.base_dir,
                env=env,
                **detach_kwargs(),
            )
        except PermissionError:
            if not IS_WINDOWS:
                raise
            # The job doesn't allow breakaway: start without it (lives while the job does).
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=registry.base_dir,
                env=env,
                creationflags=flags,
            )
    state = State(
        name=spec.name,
        pid=proc.pid,
        create_time=psutil.Process(proc.pid).create_time(),
        port=spec.port,
        url=spec.url,
        log=str(log),
        started=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    write_state(state_dir, state)
    return state


def wait_ready(state: State, deadline: float) -> str:
    """Poll until the server answers ("up"), its process dies ("dead") or time runs out."""
    while True:
        if not is_alive(state):
            return "dead"
        if ping(state.url, timeout=1.5):
            return "up"
        if time.monotonic() >= deadline:
            return "timeout"
        time.sleep(0.3)


def tail(path: Path | str, lines: int = 20) -> str:
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-lines:])


# --------------------------------------------------------------------------- commands


def _table(rows: list[list[str]], header: list[str]) -> str:
    widths = [max(len(str(r[i])) for r in [header, *rows]) for i in range(len(header))]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    return "\n".join(fmt.format(*r).rstrip() for r in [header, *rows])


def cmd_up(
    registry: Registry, state_dir: Path, names: list[str], all_: bool, timeout: float
) -> int:
    specs = registry.select(names, all_)
    started: list[tuple[ServerSpec, State]] = []
    rc = 0
    for spec in specs:
        old = read_state(state_dir, spec.name)
        if old and is_alive(old):
            print(f"{spec.name}: already running (pid {old.pid}) at {old.url}")
            continue
        remove_state(state_dir, spec.name)
        if not port_free(spec.host, spec.port):
            print(f"{spec.name}: port {spec.port} on {spec.host} is in use by another process")
            rc = 1
            continue
        started.append((spec, spawn(spec, registry, state_dir)))
    deadline = time.monotonic() + timeout
    for spec, state in started:
        result = wait_ready(state, deadline)
        if result == "up":
            print(f"{spec.name}: up (pid {state.pid}) at {state.url}")
            continue
        rc = 1
        print(f"{spec.name}: failed to start ({result}). Last log lines from {state.log}:")
        print(tail(state.log) or "  (empty log)")
        stop_tree(state)
        remove_state(state_dir, spec.name)
    return rc


def cmd_down(registry: Registry, state_dir: Path, names: list[str], all_: bool) -> int:
    if names:
        for n in names:
            if n not in registry.servers and read_state(state_dir, n) is None:
                registry.get(n)  # raises with the known names
        targets = names
    else:
        targets = known_states(state_dir)
    if not targets:
        print("Nothing is running.")
        return 0
    for name in targets:
        state = read_state(state_dir, name)
        if state is None:
            print(f"{name}: not running")
            continue
        if state.mode == "foreground" and is_alive(state):
            print(f"{name}: stopping a foreground (fg) server")
        was_running = stop_tree(state)
        remove_state(state_dir, name)
        print(f"{name}: {'stopped' if was_running else 'was not running (stale state removed)'}")
    return 0


def server_rows(registry: Registry, state_dir: Path) -> list[dict[str, Any]]:
    names = list(registry.servers) + [
        n for n in known_states(state_dir) if n not in registry.servers
    ]
    rows = []
    for name in names:
        spec = registry.servers.get(name)
        state = read_state(state_dir, name)
        url = state.url if state else spec.url if spec else "?"
        port = state.port if state else spec.port if spec else "?"
        alive = bool(state and is_alive(state))
        rows.append(
            {
                "name": name,
                "port": port,
                "pid": state.pid if alive else None,
                "url": url,
                "has_state": state is not None,
                "alive": alive,
                "in_registry": spec is not None,
            }
        )
    answers = ping_many([r["url"] for r in rows], timeout=2.0)
    for row, ok in zip(rows, answers, strict=True):
        if row["alive"]:
            row["state"] = "up" if ok else "starting"
        elif row["has_state"]:
            row["state"] = "dead"
        else:
            row["state"] = "external" if ok else "stopped"
    return rows


def cmd_status(registry: Registry, state_dir: Path, as_json: bool) -> int:
    rows = server_rows(registry, state_dir)
    if as_json:
        keys = ("name", "port", "pid", "state", "url")
        print(json.dumps([{k: r[k] for k in keys} for r in rows], indent=2))
        return 0
    table = [
        [
            r["name"] + ("" if r["in_registry"] else " *"),
            str(r["port"]),
            str(r["pid"] or "-"),
            r["state"],
            r["url"],
        ]
        for r in rows
    ]
    print(_table(table, ["NAME", "PORT", "PID", "STATE", "URL"]))
    if any(not r["in_registry"] for r in rows):
        print("* not in the registry (stale or renamed): `oc-serve down NAME` clears it")
    return 0


def cmd_logs(registry: Registry, state_dir: Path, name: str, lines: int, follow: bool) -> int:
    if name not in registry.servers and read_state(state_dir, name) is None:
        registry.get(name)
    path = log_file(state_dir, name)
    if not path.is_file():
        print(f"{name}: no log at {path}")
        return 1
    print(tail(path, lines))
    if not follow:
        return 0
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            fh.seek(0, os.SEEK_END)
            while True:
                line = fh.readline()
                if line:
                    print(line, end="", flush=True)
                else:
                    time.sleep(0.3)
    except KeyboardInterrupt:
        return 0


def _pump(name: str, stream: Any, width: int, lock: threading.Lock) -> None:
    for raw in iter(stream.readline, b""):
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        with lock:
            print(f"[{name:<{width}}] {line}", flush=True)


def cmd_fg(registry: Registry, state_dir: Path, names: list[str], all_: bool) -> int:
    specs = registry.select(names, all_)
    for spec in specs:
        old = read_state(state_dir, spec.name)
        if (old and is_alive(old)) or not port_free(spec.host, spec.port):
            print(f"{spec.name}: port {spec.port} is in use (try `oc-serve down {spec.name}`)")
            return 1
    width = max(len(s.name) for s in specs)
    lock = threading.Lock()
    children: list[tuple[ServerSpec, subprocess.Popen, State]] = []
    kwargs: dict[str, Any] = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if IS_WINDOWS else {}
    )
    try:
        for spec in specs:
            proc = subprocess.Popen(
                child_command(registry, spec.name),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=registry.base_dir,
                env=child_env(spec),
                **kwargs,
            )
            state = State(
                name=spec.name,
                pid=proc.pid,
                create_time=psutil.Process(proc.pid).create_time(),
                port=spec.port,
                url=spec.url,
                log="(foreground)",
                started=datetime.now(UTC).isoformat(timespec="seconds"),
                mode="foreground",
            )
            write_state(state_dir, state)
            children.append((spec, proc, state))
            threading.Thread(
                target=_pump, args=(spec.name, proc.stdout, width, lock), daemon=True
            ).start()
        with lock:
            for spec, _, _ in children:
                print(f"[{spec.name:<{width}}] -> {spec.url}", flush=True)
            print("Ctrl-C stops all.", flush=True)
        while any(p.poll() is None for _, p, _ in children):
            time.sleep(0.3)
        return 1  # every child exited on its own
    except KeyboardInterrupt:
        return 0
    finally:
        for spec, _, state in children:
            stop_tree(state)
            remove_state(state_dir, spec.name)


def config_for(host: str, specs: list[ServerSpec], prefix: str) -> dict[str, Any]:
    if host == "claude":
        return {"mcpServers": {f"{prefix}{s.name}": {"type": "http", "url": s.url} for s in specs}}
    if host == "opencode":
        return {
            "$schema": "https://opencode.ai/config.json",
            "mcp": {
                f"{prefix}{s.name}": {
                    "type": "remote",
                    "url": s.url,
                    "enabled": True,
                    "oauth": False,
                }
                for s in specs
            },
        }
    raise ValueError(f"Unknown host {host!r}")


def cmd_config(registry: Registry, host: str, names: list[str], prefix: str) -> int:
    specs = [registry.get(n) for n in names] if names else list(registry.servers.values())
    print(json.dumps(config_for(host, specs, prefix), indent=2))
    return 0


def cmd_run_one(registry: Registry, name: str) -> int:
    spec = registry.get(name)
    server = load_target(spec.target, registry.base_dir)
    print(f"oc-serve: {name} ({spec.target}) on {spec.url}", flush=True)
    server.run(transport="http", host=spec.host, port=spec.port, path=spec.path, show_banner=False)
    return 0


# --------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--registry", type=Path, help="registry TOML (default: repo serve.toml)")
    common.add_argument("--state-dir", type=Path, help="pid/log folder (default: .cache/run)")

    parser = argparse.ArgumentParser(
        prog="oc-serve", description="Run the project's FastMCP servers over HTTP."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd, help_ in (("up", "start servers in the background"), ("fg", "run in the foreground")):
        p = sub.add_parser(cmd, parents=[common], help=help_)
        p.add_argument("names", nargs="*")
        p.add_argument("--all", action="store_true", help="every registry server")
        if cmd == "up":
            p.add_argument("--timeout", type=float, default=30.0, help="seconds to wait (all)")

    p = sub.add_parser("down", parents=[common], help="stop servers (default: all running)")
    p.add_argument("names", nargs="*")
    p.add_argument("--all", action="store_true", help="every running server (the default)")

    p = sub.add_parser("status", parents=[common], help="show what's running")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("logs", parents=[common], help="show a server's log")
    p.add_argument("name")
    p.add_argument("-n", "--lines", type=int, default=40)
    p.add_argument("-f", "--follow", action="store_true")

    p = sub.add_parser("config", parents=[common], help="print harness config for HTTP servers")
    p.add_argument("host", choices=["claude", "opencode"])
    p.add_argument("names", nargs="*", help="default: every registry server")
    p.add_argument("--prefix", default="oc-http-", help="name prefix (default: oc-http-)")

    p = sub.add_parser("run-one", parents=[common], help=argparse.SUPPRESS)
    p.add_argument("name")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        registry = load_registry(args.registry or default_registry_path())
        state_dir = args.state_dir or default_state_dir(registry)
        match args.command:
            case "up":
                return cmd_up(registry, state_dir, args.names, args.all, args.timeout)
            case "down":
                return cmd_down(registry, state_dir, args.names, args.all)
            case "status":
                return cmd_status(registry, state_dir, args.json)
            case "logs":
                return cmd_logs(registry, state_dir, args.name, args.lines, args.follow)
            case "fg":
                return cmd_fg(registry, state_dir, args.names, args.all)
            case "config":
                return cmd_config(registry, args.host, args.names, args.prefix)
            case "run-one":
                return cmd_run_one(registry, args.name)
    except RegistryError as exc:
        print(f"oc-serve: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
