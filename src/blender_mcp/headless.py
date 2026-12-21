"""Execute a Python script in a separate Blender process."""

import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory


def _as_text(output: str | bytes | None) -> str:
    """Return captured output as stripped text.

    ``subprocess.run`` is called with ``encoding="utf-8"``, but a
    ``TimeoutExpired`` does not reliably carry decoded text: on POSIX its
    ``stdout`` is the raw bytes captured before the kill, while on Windows
    the post-kill ``communicate()`` returns a decoded string. Calling
    ``.decode()`` unconditionally therefore raises ``AttributeError`` on
    Windows instead of reporting the timeout.
    """
    if output is None:
        return ""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace").strip()
    return output.strip()


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    output: str = ""
    returncode: int | None = None
    error: str | None = None
    timed_out: bool = False


def run_headless(
    code: str, timeout: float, executable: str = "blender"
) -> ExecutionResult:
    """Run a script and report Blender's output, exit code, or timeout."""
    if not code.strip():
        return ExecutionResult(success=False, error="Provide a Python script.")
    if not math.isfinite(timeout) or timeout <= 0:
        return ExecutionResult(success=False, error="Timeout must be a positive finite number.")

    binary = shutil.which(executable)
    if binary is None:
        return ExecutionResult(
            success=False,
            error=(
                f"Blender executable {executable!r} was not found. "
                "Install Blender or set --blender-executable."
            ),
        )

    try:
        with TemporaryDirectory(prefix="blender-mcp-") as directory:
            script = Path(directory) / "script.py"
            script.write_text(code, encoding="utf-8")
            proc = subprocess.run(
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
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
    except subprocess.TimeoutExpired as error:
        return ExecutionResult(
            success=False,
            output=_as_text(error.stdout),
            timed_out=True,
            error=f"Blender did not finish within {timeout:g} seconds.",
        )
    except OSError as error:
        return ExecutionResult(success=False, error=f"Could not run Blender: {error}")

    success = proc.returncode == 0
    return ExecutionResult(
        success=success,
        returncode=proc.returncode,
        output=_as_text(proc.stdout),
        error=None if success else f"Blender exited with code {proc.returncode}.",
    )
