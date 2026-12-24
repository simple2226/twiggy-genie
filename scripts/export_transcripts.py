"""Turn archived Claude Code sessions into publishable transcripts.

Reads  .transcripts-raw/<session-id>.jsonl   (gitignored, may contain secrets)
Writes transcripts/<label>/                  (redacted JSONL plus browsable HTML)

A session's label comes from a first line such as "SESSION 01-contract".
Only secrets, email addresses and the home directory are replaced. Nothing else is edited.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
RAW_DIRECTORY = REPOSITORY / ".transcripts-raw"
OUTPUT_DIRECTORY = REPOSITORY / "transcripts"
LABEL_PATTERN = re.compile(r"\bSESSION\s+(\d{2}[a-z]?-[a-z0-9-]+)")
SECRET_NAME_PATTERN = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|DATABASE_URL|DSN")
MINIMUM_SECRET_LENGTH = 8

REDACTION_PATTERNS = {
    "credential-url": re.compile(r"\b[a-z][a-z0-9+]*://[^\s:/@\"\\]+:[^\s@\"\\]+@[^\s\"\\]+"),
    "google-key": re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    "provider-key": re.compile(r"\b(?:sk|gsk|rnd|val|lsv2|key)[-_][0-9A-Za-z_-]{16,}"),
    "github-token": re.compile(r"\b(?:gh[pousr]_|github_pat_)[0-9A-Za-z_]{20,}"),
    "twiggy-token": re.compile(r"\btwg_[0-9A-Za-z_-]{16,}"),
    "bearer": re.compile(r"(?<=Bearer )[0-9A-Za-z._~+/=-]{16,}"),
    "jwt": re.compile(r"\beyJ[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]+"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
}


def load_environment_secrets() -> list[str]:
    secrets = []
    for environment_file in REPOSITORY.glob(".env*"):
        if environment_file.name == ".env.example":
            continue
        for line in environment_file.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            value = value.strip().strip("\"'")
            is_secret = SECRET_NAME_PATTERN.search(name.upper()) is not None
            if separator and is_secret and len(value) >= MINIMUM_SECRET_LENGTH:
                secrets.append(value)
    return sorted(secrets, key=len, reverse=True)


def redact(text: str, environment_secrets: list[str]) -> tuple[str, int]:
    redaction_count = 0
    for secret in environment_secrets:
        redaction_count += text.count(secret)
        text = text.replace(secret, "[REDACTED:env]")
    for name, pattern in REDACTION_PATTERNS.items():
        text, replacements = pattern.subn(f"[REDACTED:{name}]", text)
        redaction_count += replacements
    text = text.replace(str(Path.home()), "~")
    return text, redaction_count


def message_text(entry: dict) -> str:
    content = entry.get("message", {}).get("content", "")
    if isinstance(content, str):
        return content
    text_blocks = [
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    return "\n".join(text_blocks)


def summarise(raw_text: str, session_id: str) -> dict:
    label = None
    prompt_count = 0
    timestamps = []
    for line in raw_text.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("timestamp"):
            timestamps.append(entry["timestamp"])
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        text = message_text(entry)
        if not text.strip():
            continue
        prompt_count += 1
        if label is None:
            match = LABEL_PATTERN.search(text)
            label = match.group(1) if match else None
    return {
        "label": label or f"unlabelled-{session_id[:8]}",
        "prompts": prompt_count,
        "started": min(timestamps, default=""),
    }


def render_html(transcript: Path, destination: Path) -> None:
    subprocess.run(
        ["uvx", "claude-code-transcripts", "json", str(transcript), "-o", str(destination)],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def write_index(sessions: list[dict]) -> None:
    lines = [
        "# Claude Code transcripts",
        "",
        "Complete sessions used to build this project. Secrets, email addresses and the local",
        "home directory were replaced automatically by `scripts/export_transcripts.py`;",
        "nothing else was edited. Download a folder and open `index.html` to browse it.",
        "",
        "| Session | Started (UTC) | Prompts | Redactions |",
        "| --- | --- | --- | --- |",
    ]
    for session in sorted(sessions, key=lambda item: item["started"]):
        started = session["started"][:16].replace("T", " ")
        link = f"[{session['label']}]({session['label']}/)"
        lines.append(f"| {link} | {started} | {session['prompts']} | {session['redactions']} |")
    (OUTPUT_DIRECTORY / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    raw_transcripts = sorted(RAW_DIRECTORY.glob("*.jsonl"))
    if not raw_transcripts:
        print(f"No sessions in {RAW_DIRECTORY}. Finish one Claude Code turn first.")
        return 1

    environment_secrets = load_environment_secrets()
    if OUTPUT_DIRECTORY.exists():
        shutil.rmtree(OUTPUT_DIRECTORY)
    OUTPUT_DIRECTORY.mkdir()

    sessions = []
    used_labels = set()
    for raw_transcript in raw_transcripts:
        raw_text = raw_transcript.read_text(encoding="utf-8")
        session = summarise(raw_text, raw_transcript.stem)
        if session["label"] in used_labels:
            session["label"] += f"-{raw_transcript.stem[:8]}"
        used_labels.add(session["label"])

        redacted_text, session["redactions"] = redact(raw_text, environment_secrets)
        session_directory = OUTPUT_DIRECTORY / session["label"]
        session_directory.mkdir()
        redacted_transcript = session_directory / "session.jsonl"
        redacted_transcript.write_text(redacted_text, encoding="utf-8")
        render_html(redacted_transcript, session_directory)

        subagent_directory = RAW_DIRECTORY / raw_transcript.stem / "subagents"
        for subagent_transcript in sorted(subagent_directory.glob("*.jsonl")):
            subagent_text, count = redact(
                subagent_transcript.read_text(encoding="utf-8"), environment_secrets
            )
            session["redactions"] += count
            destination = session_directory / "subagents" / subagent_transcript.name
            destination.parent.mkdir(exist_ok=True)
            destination.write_text(subagent_text, encoding="utf-8")

        sessions.append(session)
        print(f"{session['label']}: {session['prompts']} prompts, {session['redactions']} redactions")

    write_index(sessions)
    return 0


if __name__ == "__main__":
    sys.exit(main())
