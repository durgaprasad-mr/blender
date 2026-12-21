"""Expose Blender's background Python execution over MCP stdio."""

import argparse
import asyncio

from mcp.server.fastmcp import FastMCP

from .headless import BlenderInfo, ExecutionResult, blender_info, run_headless


def create_server(executable: str = "blender") -> FastMCP:
    server = FastMCP(
        "Blender MCP",
        instructions=(
            "Run Blender Python scripts using bpy in a fresh background process. "
            "Use absolute paths to open and save project files. "
            "Call blender_info first if you need the installed Blender version."
        ),
    )

    @server.tool()
    async def execute_code_headless(code: str, timeout: float = 600) -> ExecutionResult:
        """Run Blender Python code and return the output and execution status.

        Each call starts a separate Blender process. Use bpy to create or open
        a scene and save changes explicitly. The timeout is in seconds. The
        result reports success, captured output (capped, tail kept), the exit
        code, whether the call timed out, how long it took, and on failure
        the last line of Blender's traceback as the error.
        """
        # Blender runs for seconds to minutes; keep it off the event loop
        # so the server stays responsive to other MCP messages meanwhile.
        return await asyncio.to_thread(run_headless, code, timeout, executable)

    @server.tool(name="blender_info")
    async def blender_info_tool() -> BlenderInfo:
        """Report whether Blender was found, where, and its version.

        The answer is cached, so this is cheap to call before a long run
        to check the install instead of failing minutes into one.
        """
        return await asyncio.to_thread(blender_info, executable)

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
