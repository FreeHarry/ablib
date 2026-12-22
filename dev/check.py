#!/usr/bin/env -S uv run
"""Quality gate: format, lint, docstrings, types, tests with coverage.

Run ``uv run dev/check.py`` (``--fix`` applies format and lint fixes).
Stops at the first failing step. Exit code 0 = all passed.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def steps(fix: bool) -> list[list[str]]:
    """Return the commands of the gate in execution order."""
    return [
        ["ruff", "format"] if fix else ["ruff", "format", "--check"],
        ["ruff", "check", "--fix"] if fix else ["ruff", "check"],
        ["docinspector"],
        ["ty", "check"],
        ["uv", "run", "pytest", "--cov"],
    ]


def main() -> int:
    """Run the steps; return the exit code."""
    fix = "--fix" in sys.argv[1:]
    for cmd in steps(fix):
        print(f"$ {' '.join(cmd)}", flush=True)
        if subprocess.run(cmd, cwd=ROOT, check=False).returncode:
            print(f"FAILED: {' '.join(cmd)}", file=sys.stderr)
            return 1
    print("OK: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
