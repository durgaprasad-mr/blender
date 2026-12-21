"""Create and render a cube through the installed Blender MCP server."""

import argparse
import asyncio
from pathlib import Path
from textwrap import dedent

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent


def cube_script(scene_path: Path, image_path: Path) -> str:
    return dedent(f"""
        import bpy
        from mathutils import Vector

        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene

        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
        cube = bpy.context.object
        cube.name = "MCP Cube"
        blue = bpy.data.materials.new("Azure")
        blue.use_nodes = True
        blue.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
            0.035, 0.24, 0.74, 1
        )
        cube.data.materials.append(blue)
        bevel = cube.modifiers.new("Rounded edges", "BEVEL")
        bevel.width = 0.10
        bevel.segments = 4

        bpy.ops.mesh.primitive_plane_add(size=200)
        bpy.context.object.name = "Studio floor"

        bpy.ops.object.camera_add(location=(5, -7, 5))
        scene.camera = bpy.context.object
        scene.camera.rotation_euler = (
            Vector((0, 0, 0.9)) - scene.camera.location
        ).to_track_quat("-Z", "Y").to_euler()
        scene.camera.data.lens = 48

        bpy.ops.object.light_add(type="AREA", location=(1, -4, 6))
        light = bpy.context.object
        light.rotation_euler = (
            Vector((0, 0, 1)) - light.location
        ).to_track_quat("-Z", "Y").to_euler()
        light.data.energy = 1700
        light.data.shape = "DISK"
        light.data.size = 5

        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 32
        scene.cycles.use_denoising = False
        scene.render.threads_mode = "FIXED"
        scene.render.threads = 4
        scene.render.resolution_x = 480
        scene.render.resolution_y = 480
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = {str(image_path)!r}

        bpy.ops.render.render(write_still=True)
        bpy.ops.wm.save_as_mainfile(filepath={str(scene_path)!r})
        """)


async def run_demo(output_dir: Path, executable: str) -> None:
    scene_path = output_dir / "mcp-cube.blend"
    image_path = output_dir / "mcp-cube.png"
    for path in (scene_path, image_path):
        if path.exists() or path.is_symlink():
            raise SystemExit(f"File already exists: {path}. Choose a new --output-dir.")
    output_dir.mkdir(parents=True, exist_ok=True)

    server = StdioServerParameters(
        command="blender-mcp-ruben",
        args=["--blender-executable", executable],
    )
    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as client:
            await client.initialize()
            result = await client.call_tool(
                "execute_code_headless",
                {"code": cube_script(scene_path, image_path), "timeout": 120},
            )

    details = result.structuredContent or {}
    if result.isError or not details.get("success"):
        messages = "\n".join(item.text for item in result.content if isinstance(item, TextContent))
        raise SystemExit(f"Blender MCP demo failed.\n{messages}")
    if not (scene_path.is_file() and image_path.is_file()):
        raise SystemExit(
            f"Blender finished without writing both demo files.\n{details.get('output', '')}"
        )

    print(f"Saved Blender project: {scene_path}")
    print(f"Saved render: {image_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("demo-output"))
    parser.add_argument("--blender-executable", default="blender")
    args = parser.parse_args()
    asyncio.run(run_demo(args.output_dir.resolve(), args.blender_executable))


if __name__ == "__main__":
    main()
