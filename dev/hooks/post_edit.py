"""Claude PostToolUse hook: format and lint an edited Python file.

Files outside the project are skipped. Exit code 2 feeds the remaining lint
errors back to the agent.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

data = json.load(sys.stdin)
path = data.get("tool_input", {}).get("file_path", "")
if not path.endswith((".py", ".pyi")):
    sys.exit(0)
if not Path(path).resolve().is_relative_to(ROOT):
    sys.exit(0)

subprocess.run(["ruff", "format", "--quiet", path], check=False)
commands = [
    # Keeps an import whose use follows with the next edit
    ["ruff", "check", "--fix", "--unfixable", "F401", "--quiet", path],
    ["docinspector", path],
]
results = [
    subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    for cmd in commands
]
if any(result.returncode for result in results):
    for result in results:
        print(result.stdout + result.stderr, file=sys.stderr)
    sys.exit(2)
