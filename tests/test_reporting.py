"""Reporting behaviour, exercised against a fake Blender executable.

No real Blender is needed: the fake is a shell script that mimics the
parts of Blender's command-line behaviour the server depends on
(stdout text, exit codes, hanging, spawning children).
"""

import asyncio
import os
import stat
import time

import pytest

from blender_mcp.headless import (
    MAX_OUTPUT_CHARS,
    blender_info,
    extract_error,
    run_headless,
)
from blender_mcp.server import create_server

posix_only = pytest.mark.skipif(os.name != "posix", reason="fake executable is a POSIX shell script")


def fake_blender(tmp_path, body):
    script = tmp_path / "blender"
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return str(script)


@posix_only
def test_success_reports_output_and_duration(tmp_path):
    exe = fake_blender(tmp_path, "echo 'Blender quit'\nexit 0\n")
    result = run_headless("print('hi')", timeout=5, executable=exe)
    assert result.success is True
    assert result.returncode == 0
    assert result.error is None
    assert "Blender quit" in result.output
    assert result.duration_seconds >= 0
    assert result.output_truncated is False


@posix_only
def test_failure_error_is_the_traceback_last_line(tmp_path):
    exe = fake_blender(
        tmp_path,
        "echo 'Traceback (most recent call last):'\n"
        "echo '  File \"script.py\", line 1, in <module>'\n"
        "echo 'RuntimeError: MCP test error'\n"
        "exit 1\n",
    )
    result = run_headless("raise RuntimeError('MCP test error')", timeout=5, executable=exe)
    assert result.success is False
    assert result.returncode == 1
    assert result.error == "RuntimeError: MCP test error"


@posix_only
def test_huge_output_is_capped_and_keeps_the_tail(tmp_path):
    exe = fake_blender(
        tmp_path,
        "python3 -c \"print('x' * 200000); print('TAIL-MARKER')\"\n",
    )
    result = run_headless("print('hi')", timeout=10, executable=exe)
    assert result.success is True
    assert result.output_truncated is True
    assert len(result.output) <= MAX_OUTPUT_CHARS + 100
    assert result.output.endswith("TAIL-MARKER")


def test_syntax_error_is_reported_without_spawning_blender(tmp_path):
    # The executable does not exist; if validation did not run first,
    # the error would be about the missing binary instead.
    result = run_headless("def broken(:\n", timeout=5, executable=str(tmp_path / "nope"))
    assert result.success is False
    assert result.error.startswith("SyntaxError:")
    assert "line 1" in result.error


def test_oversized_script_is_rejected():
    result = run_headless("#" + "x" * 1_000_001, timeout=5)
    assert result.success is False
    assert "larger than" in result.error


def test_empty_script_is_rejected():
    assert run_headless("   \n", timeout=5).error == "Provide a Python script."


@posix_only
def test_timeout_kills_children_the_script_spawned(tmp_path):
    pid_file = tmp_path / "child.pid"
    exe = fake_blender(
        tmp_path,
        f"sleep 30 &\necho $! > {pid_file}\nwait\n",
    )
    started = time.perf_counter()
    result = run_headless("print('hi')", timeout=0.5, executable=exe)
    assert result.timed_out is True
    assert time.perf_counter() - started < 5
    child_pid = int(pid_file.read_text())
    deadline = time.time() + 3
    while time.time() < deadline:
        try:
            os.kill(child_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("child process survived the timeout kill")


@posix_only
def test_blender_info_parses_the_version(tmp_path):
    exe = fake_blender(tmp_path, "echo 'Blender 4.2.1'\necho 'build date: 2024-08-19'\n")
    blender_info.cache_clear()
    info = blender_info(exe)
    assert info.found is True
    assert info.version == "4.2.1"
    assert info.error is None


def test_blender_info_reports_a_missing_binary(tmp_path):
    blender_info.cache_clear()
    info = blender_info(str(tmp_path / "nope"))
    assert info.found is False
    assert "--blender-executable" in info.error


@pytest.mark.parametrize(
    "output,expected",
    [
        ("Traceback (most recent call last):\n  File x\nValueError: bad", "ValueError: bad"),
        ("some log\nError: file not found", "Error: file not found"),
        ("all quiet", None),
        ("", None),
    ],
)
def test_extract_error(output, expected):
    assert extract_error(output) == expected


def test_server_registers_both_tools():
    async def check():
        server = create_server("blender")
        names = {tool.name for tool in await server.list_tools()}
        assert names == {"execute_code_headless", "blender_info"}

    asyncio.run(check())
