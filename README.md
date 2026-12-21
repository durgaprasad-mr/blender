# Blender MCP

[![Blender](https://img.shields.io/badge/Blender-background%20%2F%20headless-E87D0D?logo=blender&logoColor=white)](https://www.blender.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio%20server-6B4826)](https://modelcontextprotocol.io/)
[![bpy](https://img.shields.io/badge/bpy-Blender%20Python%20API-B08954)](https://docs.blender.org/api/current/)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-C49A66)](LICENSE)

MCP server that runs Python scripts in Blender in the background. Create and edit 3D scenes, save `.blend` files, and render images from any compatible MCP client. Two tools: `execute_code_headless` runs a script, `blender_info` reports the installed Blender version.

Use `bpy` to create a scene, open or edit a `.blend` file, and render images. Each tool call runs Blender in a fresh background process and returns the script output and execution status.

## How it works

![Animated diagram: an MCP client calls execute_code_headless, a fresh Blender background process runs the bpy script, and a .blend file and rendered PNG come back](docs/how-it-works.gif)

1. Your MCP client calls `execute_code_headless` with a Python script and an optional timeout in seconds. (`blender_info` separately reports whether Blender was found and its version, cached so it is cheap to check before a long run.)
2. The server validates the script first — non-empty, under 1 MB, and syntax-checked with `compile()` — so a typo comes back in well under a millisecond with a line number instead of costing a Blender startup.
3. The server writes the script to a temporary file and starts Blender with `--background --factory-startup --disable-autoexec`, so no Blender window opens and no auto-run scripts from a `.blend` file execute. The run happens off the server's event loop, so the server stays responsive during a long render.
4. Blender runs the script with full access to the `bpy` API: build or edit a scene, save a `.blend`, render an image.
5. The tool returns `success`, the captured output, the exit code, whether the call timed out, and how long it took. On failure, `error` is the last line of Blender's traceback (for example `RuntimeError: ...`), not just an exit code. Output is capped at the last 64 KiB — the tail, where tracebacks live — with `output_truncated` set when anything was dropped. A timeout kills Blender's whole process group, including helpers your script spawned. Nothing is kept between calls, so a later call reopens the saved `.blend` file to continue editing it.

> **Security warning:** this server executes arbitrary Python code. A submitted script runs with your local account permissions and can read, write, and delete files and use the network. There is no sandbox. Only connect MCP clients you trust, and only run scripts you trust. `--disable-autoexec` stops auto-run scripts inside opened `.blend` files; it does not restrict the code you submit.

## Quickstart

Install [Blender](https://www.blender.org/download/), Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/durgaprasad-mr/blender.git
cd blender
uv sync --locked
uv run --locked blender-mcp-ruben --help
```

### Try the demo

The demo starts an MCP client, sends a Python script to the Blender MCP server, and runs that script in Blender in the background.

```sh
uv run --locked python examples/demo_cube.py
```

The command saves `demo-output/mcp-cube.blend` and `demo-output/mcp-cube.png`. Open the `.blend` file in Blender to inspect the cube, camera, and light. Use `--output-dir` to save another run in a new directory. If Blender is outside your PATH, pass `--blender-executable` followed by its full path.

![A blue cube with rounded edges on a studio floor, rendered by the Blender MCP demo](examples/mcp-cube-preview.png)

### Connect an MCP client

For a client that supports local stdio servers, add a configuration like this. Replace `/absolute/path/to/blender` with the path to your checkout.

```json
{
  "mcpServers": {
    "blender": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/blender", "run", "--locked", "blender-mcp-ruben"]
    }
  }
}
```

If Blender is outside the client's PATH, append `"--blender-executable", "/path/to/the/Blender/executable"` to `args`. On macOS, the executable is usually `/Applications/Blender.app/Contents/MacOS/Blender`. On Windows, use the full path to `blender.exe` and escape backslashes in the JSON.

### Run a script

Once your MCP client is connected, try this prompt with an absolute path on your machine.

> Use Blender MCP to create a cube named MCP Cube and save it as `/absolute/path/to/mcp-cube.blend`.

The client calls `execute_code_headless` with a Python script and an optional timeout in seconds. Here is the script for that request.

```python
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
bpy.context.object.name = "MCP Cube"
bpy.ops.wm.save_as_mainfile(filepath="/absolute/path/to/mcp-cube.blend")
```

To edit the same scene in another call, open the saved file with `bpy.ops.wm.open_mainfile` and save your changes.

## Measured overhead

Blender's own startup and render time dominate every real call and depend on the machine and scene, so [`benchmarks/bench_headless.py`](benchmarks/bench_headless.py) measures only what this server controls, using a fake executable that exits instantly. Measured on Linux x86_64, Python 3.12.3; full output in [`benchmarks/results.json`](benchmarks/results.json).

| Measurement | Median | p95 |
| --- | --- | --- |
| Syntax-error rejection, no process spawned (200 runs) | 0.022 ms | 0.030 ms |
| Spawn-and-report round trip over an instant process (50 runs) | 1.7 ms | 5.1 ms |
| 1 MB of script output, capped to 65,578 chars returned | 76 ms | 148 ms |
| Timeout accuracy: 0.3 s requested (5 runs) | 0.305 s actual | — |

## Limitations

- **No live session.** There is no viewport, no GUI control, and no scene state kept between calls. Every call pays Blender's startup cost and must open and save files explicitly, using absolute paths.
- **No sandbox.** Submitted code runs unsandboxed with your permissions (see the security warning above). Do not expose this server to untrusted clients or prompts.
- **No streaming.** Output is returned all at once when Blender exits or times out, capped at the last 64 KiB. A script that prints megabytes loses the beginning of its output; write bulk data to a file instead.
- **The syntax pre-check uses the server's Python.** Blender bundles its own Python, usually a minor version apart. Syntax newer than Blender's Python passes the pre-check and then fails inside Blender, where the traceback is reported as usual.
- **Blender is a separate install.** The server does not bundle Blender, and which `bpy` calls work depends on your Blender version.
- **Local stdio only.** The server speaks MCP over stdio for a local client; it is not a network service.

## Prototype: `prototype/freecad/`

The `prototype/freecad/` directory (~3,300 lines) is an experimental FreeCAD MCP exploration kept for reference. It is **not** part of the shipped package: it is excluded from the source distribution, not installed by `uv sync`, and not covered by the test suite (`testpaths` points at `tests/`). It is also not runnable as-is — it imports `freecad_client` / `freecad_mcp` modules that are not in the tree. The supported server is the one in `src/blender_mcp/`. See [`prototype/freecad/README.md`](prototype/freecad/README.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the tests with `uv run --locked pytest`; the MCP integration test uses Blender from PATH when available and is skipped otherwise, and the rest run against a fake Blender executable. GitHub Actions runs ruff and the test suite on Python 3.12 and 3.13 for every push and pull request to `main`.

## License

MIT. See [LICENSE](LICENSE).
