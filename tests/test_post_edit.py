"""The edit hook only handles Python files of its own project."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "dev/hooks/post_edit.py"
UNFORMATTED = '"""Fictional module."""\n\nx=1\n'
FORMATTED = '"""Fictional module."""\n\nx = 1\n'
UNUSED_IMPORT = '"""Fictional module."""\n\nimport os\n'


def run(
    tmp_path: Path, name: str, text: str
) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run a copy of the hook; return its result and the file's new text."""
    hook = tmp_path / "project/dev/hooks/post_edit.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(HOOK, hook)
    # Otherwise ruff would use the settings of the user
    (tmp_path / "project/ruff.toml").touch()
    file = tmp_path / name
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(hook)],
        input=json.dumps({"tool_input": {"file_path": str(file)}}),
        capture_output=True,
        text=True,
        check=False,
    )
    return result, file.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("project/demo.py", FORMATTED),
        ("project/demo.txt", UNFORMATTED),
        ("outside/demo.py", UNFORMATTED),
    ],
)
def test_formats_only_python_files_of_the_project(
    tmp_path: Path, name: str, expected: str
) -> None:
    result, text = run(tmp_path, name, UNFORMATTED)
    assert result.returncode == 0
    assert text == expected


def test_reports_unused_imports_without_removing_them(tmp_path: Path) -> None:
    result, text = run(tmp_path, "project/demo.py", UNUSED_IMPORT)
    assert result.returncode == 2
    assert "F401" in result.stderr
    assert text == UNUSED_IMPORT
