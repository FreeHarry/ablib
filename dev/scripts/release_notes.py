"""Print the changelog section of a version, e.g. as GitHub release notes.

Run ``uv run dev/scripts/release_notes.py VERSION [CHANGELOG]``. Pre-releases
have no section of their own and print ``[Unreleased]``, or nothing if it is
missing.
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"


def release_notes(version: str, changelog: str) -> str:
    """Return the section of ``version`` without heading and footer.

    Pre-releases use ``[Unreleased]``; the result is empty if it is missing.
    Raise :exc:`LookupError` if a stable version has no section.
    """
    # Post-releases are stable; keep in step with release.yml
    is_prerelease = re.search("a|b|rc|dev", version)
    name = "Unreleased" if is_prerelease else version
    match = re.search(
        rf"^## \[{re.escape(name)}\][^\n]*\n(.*?)(?=^## \[|^---$|\Z)",
        changelog,
        re.DOTALL | re.MULTILINE,
    )
    if not match:
        if is_prerelease:
            return ""
        raise LookupError(f"No changelog section found for {name}.")
    return match[1].strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Print release notes.")
    parser.add_argument("version")
    parser.add_argument("changelog", nargs="?", type=Path, default=CHANGELOG)
    args = parser.parse_args()
    try:
        text = args.changelog.read_text(encoding="utf-8")
        print(release_notes(args.version, text))
    except (LookupError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
