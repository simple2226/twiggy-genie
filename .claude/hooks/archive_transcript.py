"""Copy the current Claude Code transcript into .transcripts-raw/ (gitignored).

Runs after every turn and at session end, so a crash loses at most one turn.
All git worktrees archive into the main checkout.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def find_main_checkout(project_directory: Path) -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=project_directory,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return project_directory
    return Path(result.stdout.strip()).parent


def main() -> None:
    hook_input = json.load(sys.stdin)
    transcript_path = Path(hook_input["transcript_path"]).expanduser()
    if not transcript_path.exists():
        return

    project_directory = Path(os.environ.get("CLAUDE_PROJECT_DIR", hook_input["cwd"]))
    archive_directory = find_main_checkout(project_directory) / ".transcripts-raw"
    archive_directory.mkdir(exist_ok=True)
    shutil.copy2(transcript_path, archive_directory / transcript_path.name)

    subagent_directory = transcript_path.with_suffix("") / "subagents"
    if subagent_directory.is_dir():
        destination = archive_directory / transcript_path.stem / "subagents"
        shutil.copytree(subagent_directory, destination, dirs_exist_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # An archive problem must never block the session.
        print(f"Transcript archive failed: {error}", file=sys.stderr)
        sys.exit(1)
