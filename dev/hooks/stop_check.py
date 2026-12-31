"""Claude Stop hook: block stopping while the quality gate fails.

Runs only if code, package data, tests or dependencies changed since the
last commit.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
WATCHED = ["src", "tests", "*.py", "pyproject.toml", "uv.lock"]

data = json.load(sys.stdin)
if data.get("stop_hook_active"):  # already blocked once: avoid loops
    sys.exit(0)

changed = subprocess.run(
    ["git", "status", "--porcelain", "--", *WATCHED],
    cwd=ROOT,
    capture_output=True,
    text=True,
    check=False,
).stdout
if not changed:
    sys.exit(0)

result = subprocess.run(
    ["uv", "run", "dev/scripts/check.py"],
    cwd=ROOT,
    capture_output=True,
    text=True,
    check=False,
)
if result.returncode:
    print(result.stdout[-3000:] + result.stderr[-2000:], file=sys.stderr)
    sys.exit(2)
