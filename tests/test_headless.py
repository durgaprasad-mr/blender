import asyncio
import shutil

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from blender_mcp.headless import run_headless


def test_missing_blender_returns_a_clear_error(tmp_path):
    result = run_headless("print('hello')", timeout=5, executable=str(tmp_path / "blender"))
    assert result.success is False
    assert "--blender-executable" in result.error


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_timeout_returns_a_clear_error(timeout):
    result = run_headless("print('hello')", timeout=timeout)
    assert result.success is False
    assert "positive finite" in result.error


@pytest.mark.skipif(shutil.which("blender") is None, reason="Blender is required for this test")
def test_installed_mcp_runs_blender_scripts(tmp_path):
    scene_path = tmp_path / "mcp-cube.blend"

    async def check():
        params = StdioServerParameters(command="blender-mcp-ruben")
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as client:
                await client.initialize()
                tools = await client.list_tools()
                assert "execute_code_headless" in {tool.name for tool in tools.tools}

                created = await client.call_tool(
                    "execute_code_headless",
                    {
                        "code": (
                            "import bpy\n"
                            "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
                            "bpy.ops.mesh.primitive_cube_add()\n"
                            "bpy.context.object.name = 'MCP Cube'\n"
                            f"bpy.ops.wm.save_as_mainfile(filepath={str(scene_path)!r})\n"
                        ),
                        "timeout": 30,
                    },
                )
                assert not created.isError, created
                assert created.structuredContent["success"] is True, created
                assert scene_path.is_file()

                reopened = await client.call_tool(
                    "execute_code_headless",
                    {
                        "code": (
                            "import bpy\n"
                            f"bpy.ops.wm.open_mainfile(filepath={str(scene_path)!r})\n"
                            "assert bpy.data.objects['MCP Cube'].type == 'MESH'\n"
                            "print('Verified the saved cube')\n"
                        ),
                        "timeout": 30,
                    },
                )
                assert reopened.structuredContent["success"] is True, reopened
                assert "Verified the saved cube" in reopened.structuredContent["output"]

                failed = await client.call_tool(
                    "execute_code_headless",
                    {"code": "raise RuntimeError('MCP test error')", "timeout": 30},
                )
                assert failed.structuredContent["success"] is False, failed
                assert failed.structuredContent["returncode"] == 1
                assert "RuntimeError: MCP test error" in failed.structuredContent["output"]

                timed_out = await client.call_tool(
                    "execute_code_headless",
                    {"code": "import time; time.sleep(60)", "timeout": 1},
                )
                assert timed_out.structuredContent["success"] is False, timed_out
                assert timed_out.structuredContent["timed_out"] is True

    asyncio.run(check())
