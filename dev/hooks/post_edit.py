"""Claude PostToolUse hook: format and lint an edited Python file.

Exit code 2 feeds the remaining lint errors back to the agent.
"""

import json
import subprocess
import sys

data = json.load(sys.stdin)
path = data.get("tool_input", {}).get("file_path", "")
if not path.endswith((".py", ".pyi")):
    sys.exit(0)

subprocess.run(["ruff", "format", "--quiet", path], check=False)
result = subprocess.run(
    ["ruff", "check", "--fix", "--quiet", path],
    capture_output=True,
    text=True,
    check=False,
)
if result.returncode:
    print(result.stdout + result.stderr, file=sys.stderr)
    sys.exit(2)
