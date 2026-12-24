#!/usr/bin/env bash
# Fast checks only. Tests run separately because they need a database.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f backend/pyproject.toml ]; then
  echo "No backend yet; nothing to check."
  exit 0
fi

uv run --project backend ruff format --check backend
uv run --project backend ruff check backend
uv run --project backend pyright --project backend
