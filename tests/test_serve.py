"""Tests for the HTTP launcher (src/oc_fastmcp/scripts/serve.py)."""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import psutil
import pytest
from fastmcp import Client

from oc_fastmcp.scripts import serve
from oc_fastmcp.scripts.serve import (
    REPO_ROOT,
    RegistryError,
    State,
    child_command,
    child_env,
    config_for,
    load_registry,
    load_target,
    main,
    read_state,
    write_state,
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def write_registry(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "serve.toml"
    path.write_text(body, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- registry


def test_repo_registry_loads_and_targets_import():
    registry = load_registry(REPO_ROOT / "serve.toml")
    assert {"hello", "csv", "gateway", "gateway-code"} <= set(registry.servers)
    assert len({s.port for s in registry.servers.values()}) == len(registry.servers)
    for spec in registry.servers.values():
        assert hasattr(load_target(spec.target, registry.base_dir), "run")


def test_defaults_env_resolution_and_selection(tmp_path):
    path = write_registry(
        tmp_path,
        """
[defaults]
host = "0.0.0.0"
path = "/m"

[servers.a]
target = "oc_fastmcp.servers.hello"
port = 9001
default = true
env = { OC_FASTMCP_DATA_DIR = "data", MODE = "code", ABS_DIR = "@ABS@" }

[servers.b]
target = "oc_fastmcp.servers.hello"
port = 9002
host = "127.0.0.2"
""".replace("@ABS@", tmp_path.as_posix()),
    )
    reg = load_registry(path)
    a, b = reg.servers["a"], reg.servers["b"]
    assert a.url == "http://127.0.0.1:9001/m"  # wildcard bind, loopback connect
    assert b.url == "http://127.0.0.2:9002/m"
    env = dict(a.env)
    assert env["OC_FASTMCP_DATA_DIR"] == str((tmp_path / "data").resolve())
    assert env["MODE"] == "code"  # not a path key: left alone
    assert Path(env["ABS_DIR"]) == tmp_path
    assert [s.name for s in reg.select([])] == ["a"]
    assert [s.name for s in reg.select([], all_=True)] == ["a", "b"]
    assert [s.name for s in reg.select(["b"])] == ["b"]
    with pytest.raises(RegistryError, match="Unknown server 'c'"):
        reg.select(["c"])


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ('[servers.a]\ntarget = "m"\nport = 1\n[servers.b]\ntarget = "m"\nport = 1\n', "already"),
        ("[servers.a]\nport = 1\n", "target"),
        ('[servers.a]\ntarget = "m"\nport = "80"\n', "port"),
        ('[servers.a]\ntarget = "m"\nport = 1\nprot = 2\n', "unknown keys"),
        ("[defaults]\nhost = 'x'\n", "no \\[servers"),
        ("not toml =", "serve.toml"),
    ],
)
def test_registry_errors(tmp_path, body, message):
    with pytest.raises(RegistryError, match=message):
        load_registry(write_registry(tmp_path, body))


def test_no_defaults_needs_names(tmp_path):
    reg = load_registry(write_registry(tmp_path, '[servers.a]\ntarget = "m"\nport = 1\n'))
    with pytest.raises(RegistryError, match="default = true"):
        reg.select([])


# --------------------------------------------------------------------------- targets


def test_load_target_module_attr_and_file(tmp_path):
    assert load_target("oc_fastmcp.servers.hello:mcp", tmp_path).name == "hello"
    lab = tmp_path / "lab"
    lab.mkdir()
    (lab / "helper.py").write_text("NAME = 'from-file'\n", encoding="utf-8")
    (lab / "srv.py").write_text(
        "from fastmcp import FastMCP\nfrom helper import NAME\nserver = FastMCP(NAME)\n",
        encoding="utf-8",
    )
    assert load_target("lab/srv.py:server", tmp_path).name == "from-file"
    assert load_target(str(lab / "srv.py") + ":server", Path("/elsewhere")).name == "from-file"
    with pytest.raises(RegistryError, match="no attribute 'mcp'"):
        load_target("lab/srv.py", tmp_path)
    with pytest.raises(RegistryError, match="not found"):
        load_target("lab/missing.py", tmp_path)


# --------------------------------------------------------------------------- commands


def test_child_command_and_env(tmp_path):
    path = write_registry(tmp_path, '[servers.a]\ntarget = "m"\nport = 1\nenv = { X = "1" }\n')
    reg = load_registry(path)
    cmd = child_command(reg, "a")
    assert cmd[:4] == [sys.executable, "-m", "oc_fastmcp.scripts.serve", "run-one"]
    assert cmd[4:] == ["a", "--registry", str(reg.path)]
    env = child_env(reg.servers["a"], base={"KEEP": "k", "X": "0"})
    assert env["KEEP"] == "k" and env["X"] == "1" and env["PYTHONUNBUFFERED"] == "1"


def test_config_shapes(tmp_path):
    reg = load_registry(write_registry(tmp_path, '[servers.a]\ntarget = "m"\nport = 9100\n'))
    specs = list(reg.servers.values())
    assert config_for("claude", specs, "p-") == {
        "mcpServers": {"p-a": {"type": "http", "url": "http://127.0.0.1:9100/mcp"}}
    }
    oc = config_for("opencode", specs, "p-")
    assert oc["mcp"]["p-a"] == {
        "type": "remote",
        "url": "http://127.0.0.1:9100/mcp",
        "enabled": True,
        "oauth": False,
    }


def test_config_cli_prints_json(tmp_path, capsys):
    path = write_registry(tmp_path, '[servers.a]\ntarget = "m"\nport = 9100\n')
    assert main(["config", "claude", "--registry", str(path)]) == 0
    assert "oc-http-a" in json.loads(capsys.readouterr().out)["mcpServers"]


def test_unknown_name_exit_code(tmp_path, capsys):
    path = write_registry(tmp_path, '[servers.a]\ntarget = "m"\nport = 9100\n')
    assert main(["up", "nope", "--registry", str(path), "--state-dir", str(tmp_path)]) == 2
    assert "Unknown server 'nope'" in capsys.readouterr().err


def test_dead_state_reported_and_cleared(tmp_path, capsys):
    path = write_registry(tmp_path, f'[servers.a]\ntarget = "m"\nport = {free_port()}\n')
    state_dir = tmp_path / "run"
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    ctime = psutil.Process(proc.pid).create_time()
    proc.wait()
    write_state(state_dir, State("a", proc.pid, ctime, 1, "http://127.0.0.1:1/mcp", "x", "t"))
    common = ["--registry", str(path), "--state-dir", str(state_dir)]
    assert main(["status", "--json", *common]) == 0
    assert json.loads(capsys.readouterr().out)[0]["state"] == "dead"
    (state_dir / "mcp-http.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    assert main(["down", *common]) == 0
    out = capsys.readouterr().out
    assert "stale state removed" in out and "mcp-http" not in out
    assert read_state(state_dir, "a") is None


def test_up_status_down_roundtrip(tmp_path, capsys):
    port = free_port()
    path = write_registry(
        tmp_path,
        f'[servers.hi]\ntarget = "oc_fastmcp.servers.hello"\nport = {port}\ndefault = true\n',
    )
    state_dir = tmp_path / "run"
    common = ["--registry", str(path), "--state-dir", str(state_dir)]
    url = f"http://127.0.0.1:{port}/mcp"

    assert main(["up", "--timeout", "60", *common]) == 0, capsys.readouterr().out
    state = read_state(state_dir, "hi")
    try:
        assert state is not None and serve.is_alive(state)

        async def tools() -> set[str]:
            async with Client(url) as client:
                return {t.name for t in await client.list_tools()}

        assert "greet" in asyncio.run(tools())

        capsys.readouterr()
        assert main(["up", *common]) == 0
        assert "already running" in capsys.readouterr().out

        assert main(["status", "--json", *common]) == 0
        assert json.loads(capsys.readouterr().out) == [
            {"name": "hi", "port": port, "pid": state.pid, "state": "up", "url": url}
        ]

        # A port held by an unmanaged process: `up` refuses, `status` says "external".
        state_file = state_dir / "hi.json"
        saved = state_file.read_text(encoding="utf-8")
        state_file.unlink()
        assert main(["status", "--json", *common]) == 0
        assert json.loads(capsys.readouterr().out)[0]["state"] == "external"
        assert main(["up", *common]) == 1
        assert "in use by another process" in capsys.readouterr().out
        state_file.write_text(saved, encoding="utf-8")

        assert main(["down", "hi", *common]) == 0
        assert "hi: stopped" in capsys.readouterr().out
        assert not serve.is_alive(state)
        assert serve.port_free("127.0.0.1", port)
        assert main(["status", "--json", *common]) == 0
        assert json.loads(capsys.readouterr().out)[0]["state"] == "stopped"
        assert main(["logs", "hi", *common]) == 0
        assert "oc-serve: hi" in capsys.readouterr().out
    finally:
        if state is not None:
            serve.stop_tree(state)


def test_up_reports_a_crashing_server(tmp_path, capsys):
    (tmp_path / "boom.py").write_text("raise SystemExit('boom at import')\n", encoding="utf-8")
    path = write_registry(tmp_path, f'[servers.boom]\ntarget = "boom.py"\nport = {free_port()}\n')
    state_dir = tmp_path / "run"
    rc = main(["up", "boom", "--registry", str(path), "--state-dir", str(state_dir)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "failed to start (dead)" in out and "boom at import" in out
    assert read_state(state_dir, "boom") is None
