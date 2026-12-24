#!/usr/bin/env bash
# Installs project-level skills for Claude Code and records them in skills-lock.json.
set -euo pipefail
cd "$(dirname "$0")/.."

add_skill() {
  npx -y skills add "$1" --skill "$2" --agent claude-code --project --copy -y
}

add_skill anthropics/skills frontend-design
add_skill anthropics/skills mcp-builder
add_skill browser-use/browser-use browser-use
add_skill obra/superpowers requesting-code-review
add_skill valyuAI/skills valyu-best-practices
add_skill github/awesome-copilot excalidraw-diagram-generator

# LangChain removed its dedicated LangGraph skills from the main branch on 15 November 2026.
# These are pinned to the last commit that contained them.
LANGGRAPH_SKILLS="https://github.com/langchain-ai/langchain-skills/tree/32d6228affabb653720d6c20187a8a7afc292478/config/skills"
add_skill "$LANGGRAPH_SKILLS/langgraph-fundamentals" langgraph-fundamentals
add_skill "$LANGGRAPH_SKILLS/langgraph-persistence" langgraph-persistence
add_skill "$LANGGRAPH_SKILLS/langgraph-human-in-the-loop" langgraph-human-in-the-loop

# An earlier version of this script installed this one; it steers new agents to Deep Agents.
rm -rf .claude/skills/langchain-build-agent

# The browser-use skill drives this command-line tool.
uv tool install browser-use

ls .claude/skills
