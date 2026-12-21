"""Execute a Python script in a separate Blender process.

Design notes, because the interesting failures are all in reporting:

* Syntax is checked with ``compile()`` before Blender is spawned, so a
  typo costs microseconds and comes back with a line number instead of
  costing a full Blender startup. The check uses the server's Python;
  Blender's bundled Python can differ by a minor version, so code using
  syntax newer than Blender's Python still fails inside Blender (and is
  reported from its traceback).
* On failure, ``error`` carries the last line of Blender's traceback
  (for example ``RuntimeError: MCP test error``) instead of only an exit
  code the caller has to go digging through ``output`` to interpret.
* Output is capped at the last ``MAX_OUTPUT_CHARS`` characters. The tail
  is kept because that is where tracebacks live; ``output_truncated``
  says whether anything was dropped.
* A timeout kills the whole process group, not just Blender, so helper
  processes a script spawned do not outlive the call (POSIX; on Windows
  the process tree is killed with ``taskkill /T``).
"""

import math
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_CODE_BYTES = 1_000_000
MAX_OUTPUT_CHARS = 65_536
_TRUNCATION_MARKER = "[output truncated; showing the last part]\n"


def _as_text(output: str | bytes | None) -> str:
    """Return captured output as stripped text.

    Captured output is bytes when it comes from ``communicate()`` on a
    pipe, but a ``TimeoutExpired`` does not reliably carry the same type
    on every platform, so decode defensively instead of assuming.
    """
    if output is None:
        return ""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace").strip()
    return output.strip()


def _cap_output(text: str) -> tuple[str, bool]:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text, False
    return _TRUNCATION_MARKER + text[-MAX_OUTPUT_CHARS:], True


def extract_error(output: str) -> str | None:
    """Pull the actionable line out of Blender's output, if there is one."""
    lines = [line.rstrip() for line in output.splitlines()]
    for index, line in enumerate(lines):
        if line.startswith("Traceback (most recent call last):"):
            tail = [entry.strip() for entry in lines[index + 1:] if entry.strip()]
            if tail:
                return tail[-1]
    for line in reversed(lines):
        if line.startswith("Error:"):
            return line.strip()
    return None


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    output: str = ""
    returncode: int | None = None
    error: str | None = None
    timed_out: bool = False
    duration_seconds: float = 0.0
    output_truncated: bool = False


@dataclass(frozen=True)
class BlenderInfo:
    found: bool
    executable: str
    version: str | None = None
    error: str | None = None


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    elif os.name == "nt":  # pragma: no cover - exercised on Windows only
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    try:
        proc.kill()
    except OSError:
        pass


def _validate(code: str, timeout: float) -> str | None:
    if not code.strip():
        return "Provide a Python script."
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return f"Script is larger than {MAX_CODE_BYTES} bytes."
    if not math.isfinite(timeout) or timeout <= 0:
        return "Timeout must be a positive finite number."
    try:
        compile(code, "<script>", "exec")
    except SyntaxError as error:
        location = f" (line {error.lineno})" if error.lineno else ""
        return f"SyntaxError: {error.msg}{location}"
    except ValueError as error:  # e.g. null bytes in the source
        return f"Invalid script: {error}"
    return None


def run_headless(
    code: str, timeout: float, executable: str = "blender"
) -> ExecutionResult:
    """Run a script and report Blender's output, exit code, or timeout."""
    started = time.perf_counter()

    def finish(result: ExecutionResult) -> ExecutionResult:
        return ExecutionResult(
            **{**result.__dict__,
               "duration_seconds": round(time.perf_counter() - started, 3)}
        )

    problem = _validate(code, timeout)
    if problem is not None:
        return finish(ExecutionResult(success=False, error=problem))

    binary = shutil.which(executable)
    if binary is None:
        return finish(ExecutionResult(
            success=False,
            error=(
                f"Blender executable {executable!r} was not found. "
                "Install Blender or set --blender-executable."
            ),
        ))

    try:
        with TemporaryDirectory(prefix="blender-mcp-") as directory:
            script = Path(directory) / "script.py"
            script.write_text(code, encoding="utf-8")
            proc = subprocess.Popen(
                [
                    binary,
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(script),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=os.name == "posix",
            )
            try:
                stdout, _ = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill_tree(proc)
                try:
                    stdout, _ = proc.communicate(timeout=5)
                except (subprocess.TimeoutExpired, OSError, ValueError):
                    stdout = b""
                output, truncated = _cap_output(_as_text(stdout))
                return finish(ExecutionResult(
                    success=False,
                    output=output,
                    timed_out=True,
                    output_truncated=truncated,
                    error=f"Blender did not finish within {timeout:g} seconds.",
                ))
    except OSError as error:
        return finish(ExecutionResult(
            success=False, error=f"Could not run Blender: {error}"
        ))

    output, truncated = _cap_output(_as_text(stdout))
    success = proc.returncode == 0
    return finish(ExecutionResult(
        success=success,
        returncode=proc.returncode,
        output=output,
        output_truncated=truncated,
        error=None if success else (
            extract_error(output) or f"Blender exited with code {proc.returncode}."
        ),
    ))


@lru_cache(maxsize=8)
def blender_info(executable: str = "blender") -> BlenderInfo:
    """Report the Blender binary and version; cached per executable."""
    binary = shutil.which(executable)
    if binary is None:
        return BlenderInfo(
            found=False,
            executable=executable,
            error=(
                f"Blender executable {executable!r} was not found. "
                "Install Blender or set --blender-executable."
            ),
        )
    try:
        proc = subprocess.run(
            [binary, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return BlenderInfo(
            found=True, executable=binary,
            error=f"Could not run Blender: {error}",
        )
    match = re.search(r"Blender\s+(\d+\.\d+(?:\.\d+)?)", _as_text(proc.stdout))
    return BlenderInfo(
        found=True,
        executable=binary,
        version=match.group(1) if match else None,
        error=None if match else "Could not parse the Blender version.",
    )
