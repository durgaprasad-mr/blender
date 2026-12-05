"""Expose Blender's background Python execution over MCP stdio."""

import argparse

from mcp.server.fastmcp import FastMCP

from .headless import ExecutionResult, run_headless


def create_server(executable: str = "blender") -> FastMCP:
    server = FastMCP(
        "Blender MCP",
        instructions=(
            "Run Blender Python scripts using bpy in a fresh background process. "
            "Use absolute paths to open and save project files."
        ),
    )

    @server.tool()
    def execute_code_headless(code: str, timeout: float = 600) -> ExecutionResult:
        """Run Blender Python code and return the output and execution status.

        Each call starts a separate Blender process. Use bpy to create or open
        a scene and save changes explicitly. The timeout is in seconds.
        """
        return run_headless(code, timeout, executable)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a Blender MCP server over stdio.")
    parser.add_argument(
        "--blender-executable",
        default="blender",
        help="Blender executable name on PATH or its full path.",
    )
    args = parser.parse_args()
    create_server(args.blender_executable).run(transport="stdio")


if __name__ == "__main__":
    main()
