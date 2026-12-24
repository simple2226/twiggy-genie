"""Send Claude back to work if changed Python code fails lint or type checks."""

import json
import os
import subprocess
import sys
from pathlib import Path

MAXIMUM_OUTPUT_CHARACTERS = 4000


def has_changed_python(project_directory: Path) -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", "backend", "evals"],
        cwd=project_directory,
        capture_output=True,
        text=True,
    )
    return any(line.strip().endswith(".py") for line in result.stdout.splitlines())


def main() -> int:
    hook_input = json.load(sys.stdin)
    already_sent_back_once = hook_input.get("stop_hook_active", False)
    if already_sent_back_once:
        return 0

    project_directory = Path(os.environ.get("CLAUDE_PROJECT_DIR", hook_input["cwd"]))
    if not (project_directory / "backend" / "pyproject.toml").exists():
        return 0
    if not has_changed_python(project_directory):
        return 0

    result = subprocess.run(
        ["bash", "scripts/check.sh"],
        cwd=project_directory,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return 0

    output = (result.stdout + result.stderr)[-MAXIMUM_OUTPUT_CHARACTERS:]
    print(f"scripts/check.sh failed. Fix this before finishing:\n{output}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
