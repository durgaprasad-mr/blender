# Contributing

Thanks for helping improve Blender MCP. The supported server is the small
package in `src/blender_mcp/`; it exposes two MCP tools,
`execute_code_headless`, which runs a Python script in a fresh Blender
background process, and `blender_info`, which reports the installed
Blender version.

## Setup

Install [Blender](https://www.blender.org/download/) (optional for most
tests), Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/), then:

```sh
git clone https://github.com/durgaprasad-mr/blender.git
cd blender
uv sync --locked
uv run --locked pytest
```

The MCP integration test uses Blender from PATH when available and is
skipped otherwise, so the rest of the suite runs without Blender installed.
To try the demo end to end (requires Blender):

```sh
uv run --locked python examples/demo_cube.py
```

## Making changes

- Keep the scope tight: headless execution only, no GUI session, no state between
  calls. Open an issue first for anything that changes that shape.
- Add or update tests in `tests/` for behaviour changes. Timeout, error,
  and missing-Blender paths should stay covered without needing a real
  Blender install (a fake executable, as in `tests/test_reporting.py`,
  works).
- Run `ruff check src tests benchmarks examples` before pushing; CI runs
  it plus the tests on Python 3.12 and 3.13. If you change reporting
  behaviour, re-run `python benchmarks/bench_headless.py --output
  benchmarks/results.json` and update the README numbers from its output.
- Do not weaken the execution safety flags (`--background`,
  `--factory-startup`, `--disable-autoexec`) or the input validation in
  `src/blender_mcp/headless.py`. This server runs arbitrary code by design;
  the README's security warning must stay accurate.
- `prototype/freecad/` is an unsupported reference prototype (see its
  README). It is excluded from the package and the test suite; please do
  not build new work on it without discussing first.

## Pull requests

- Describe what changed and how you tested it, including whether the
  Blender-gated integration test ran or was skipped.
- Keep commits focused and messages about the change itself.
