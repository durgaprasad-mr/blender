# Blender MCP

Run Blender Python scripts from an MCP client. Use `bpy` to create a scene, open or edit a `.blend` file, and render images. Each tool call runs Blender in a fresh background process and returns the script output and execution status.

## Install from this repository

Install [Blender](https://www.blender.org/download/), Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/durgaprasad-mr/blender.git
cd blender
uv sync --locked
uv run --locked blender-mcp-ruben --help
```

## Try the demo

The demo starts an MCP client, sends a Python script to the Blender MCP server, and runs that script in Blender in the background.

```sh
uv run --locked python examples/demo_cube.py
```

The command saves `demo-output/mcp-cube.blend` and `demo-output/mcp-cube.png`. Open the `.blend` file in Blender to inspect the cube, camera, and light. Use `--output-dir` to save another run in a new directory. If Blender is outside your PATH, pass `--blender-executable` followed by its full path.

![A blue cube with rounded edges on a studio floor, rendered by the Blender MCP demo](examples/mcp-cube-preview.png)

## Connect an MCP client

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

## Run a script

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

Run scripts you trust because Blender executes them with your local account permissions. To edit the same scene in another call, open the saved file with `bpy.ops.wm.open_mainfile` and save your changes.

Run the tests with `uv run --locked pytest`. The MCP integration test uses Blender from PATH when available.
