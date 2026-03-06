# CLAUDE.md — Automated SDLC Module

## Project Purpose
Module 4 of a larger platform that automates the full software development lifecycle.
It connects JIRA (project management) → Claude API (validation) → Claude Code SDK (agentic execution) → Codebase (file system) → Git (version control) → Database (schema sync) in a single automated pipeline.

## Tech Stack
- **Orchestration**: Custom async pipeline (`src/pipeline.py`)
- **LLM — Validation**: Claude API via `anthropic` SDK
- **LLM — Code Execution**: Claude Code SDK (`claude-code-sdk`)
- **Project Management**: JIRA via `jira` Python SDK
- **Version Control**: GitPython
- **Database Migrations**: SQLAlchemy + Alembic
- **Config**: Pydantic Settings + python-dotenv
- **CLI**: Typer + Rich
- **Testing**: pytest + pytest-asyncio
- **Linting**: Ruff

## Project Structure
```
automated-sdlc/
├── CLAUDE.md               # This file — Claude Code instructions
├── ARCHITECTURE.md         # System design and data flow
├── AGENTS.md               # Pipeline nodes and agent responsibilities
├── TASKS.md                # Build progress tracker
├── docs/
│   └── module4.md          # Full Module 4 spec
├── config/
│   └── settings.py         # Pydantic settings (env vars)
├── src/
│   ├── state/
│   │   └── sdlc_state.py   # Shared state schema (SDLCState TypedDict)
│   ├── agents/
│   │   ├── planner_agent.py    # Generate backlog from problem + create in JIRA
│   │   ├── jira_agent.py       # Fetch epics/stories, update JIRA status
│   │   ├── validator_agent.py  # Validate story completeness via Claude API
│   │   ├── code_agent.py       # Implement story via Claude Code SDK sub-agent
│   │   ├── test_agent.py       # Run pytest, parse results
│   │   └── git_agent.py        # Stage, commit, push, map to ticket
│   ├── tools/
│   │   ├── jira_tool.py        # Plain Python functions for JIRA
│   │   ├── git_tool.py         # Plain Python functions for Git
│   │   ├── filesystem_tool.py  # Plain Python functions for file I/O
│   │   └── db_tool.py          # Plain Python functions for Alembic/SQLAlchemy
│   ├── pipeline.py         # Async pipeline runner (replaces LangGraph)
│   └── graph.py            # Backward-compat shim wrapping pipeline.py
├── main.py                 # Typer CLI entry point
└── tests/
    ├── test_validator.py
    ├── test_jira_tool.py
    ├── test_git_tool.py
    ├── test_code_agent.py
    ├── test_graph.py
    ├── test_db_tool.py
    └── test_planner_agent.py
```

## Environment Variables (required in .env)
```
ANTHROPIC_API_KEY=sk-ant-...
CLAUDE_MODEL=claude-sonnet-4-6
JIRA_URL=https://yourproject.atlassian.net
JIRA_USER=your@email.com
JIRA_TOKEN=your_api_token
GIT_REPO_PATH=/path/to/target/repo
DB_URL=postgresql://user:pass@localhost:5432/dbname
```

## How to Run
```bash
# Prerequisites — install Claude Code CLI (required by claude-code-sdk)
npm install -g @anthropic-ai/claude-code

# Install Python dependencies
pip install -e ".[dev]"

# Generate a JIRA backlog from a plain-English problem (dry-run preview)
sdlc plan --problem "Build a user auth system" --project PROJ --dry-run

# Generate and create epics + stories in JIRA
sdlc plan --problem "Build a user auth system" --project PROJ

# Run the full SDLC pipeline for an Epic
sdlc run --epic EPIC-123

# Validate stories only (no code changes)
sdlc validate --epic EPIC-123

# Create a single story manually
sdlc create-story --epic EPIC-123 --project PROJ --title "..." --description "..."

# Run tests
pytest

# Lint
ruff check src/
```

## Key Conventions
- All pipeline nodes are async functions: `async def node_name(state: SDLCState) -> SDLCState`
- Tools are plain Python functions — no decorators, called directly
- Settings are always loaded via `config/settings.py`, never hardcoded
- All secrets come from `.env`, never committed
- Claude model: `claude-sonnet-4-6` (default), configurable via `CLAUDE_MODEL` env var
- Use `loguru` for all logging, not `print`
- Errors in nodes update `state["error"]` and cause the pipeline to stop

## Pipeline Flow Summary
```
fetch_stories → validate_story → execute_code → run_tests → sync_git → update_jira → END
                     |                |
                  (invalid)        (fail + retry_count < 2)
                     |                |
                    END           execute_code (retry, max 2)
```

## Claude Usage
- **`generate_backlog`** — uses Claude API directly (`anthropic.AsyncAnthropic`)
  - Problem statement → structured JSON (epics + stories)
  - `max_tokens=8192` (large output for 7 epics × 5 stories)
  - Called by `sdlc plan` before any JIRA writes
- **`validate_story_node`** — uses Claude API directly (`anthropic.AsyncAnthropic`)
  - Simple prompt → JSON response
  - Checks story completeness: description, acceptance criteria, scope
- **`execute_code_node`** — uses Claude Code SDK (`claude_code_sdk.query`)
  - Spawns a Claude Code sub-agent inside `GIT_REPO_PATH`
  - Agent has: Read, Write, Edit, Bash, Glob, Grep tools
  - Autonomously reads existing code, implements the story, runs tests
  - Pipeline detects changed files via `git status` after the agent finishes

## Build Status
See `TASKS.md` for current progress.
