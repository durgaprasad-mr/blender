# Prototype: FreeCAD MCP exploration (unsupported)

This directory holds an experimental FreeCAD MCP prototype (~3,300 lines
across `src/` and `tests/`): a larger, multi-tool server design with a
FreeCAD client, operation handlers, async status reporting, and a parts
library. It is kept in the repository for reference only.

**It is not part of the shipped product:**

- It is excluded from the source distribution (`pyproject.toml` excludes
  `prototype` from the sdist) and is not installed by `uv sync`.
- It is not covered by the test suite; `testpaths` points at the top-level
  `tests/` directory, so nothing here runs in CI or `uv run pytest`.
- It is not runnable as-is: the code imports `freecad_client` /
  `freecad_mcp` modules that are not present in this tree (the client file
  here is named `blender_client.py`), so importing the prototype server
  fails.

The supported server is the Blender one in the top-level
`src/blender_mcp/` — a single `execute_code_headless` tool that runs `bpy`
scripts in a fresh Blender background process. See the
[main README](../../README.md).
