# CLAUDE.md — Automated SDLC Module

## Project Purpose
Module 4 of a larger platform that automates the full software development lifecycle.
It connects JIRA (project management) → LangGraph (orchestration) → Gemini (LLM reasoning) → Codebase (file system) → Git (version control) → Database (schema sync) in a single automated pipeline.

## Tech Stack
- **Orchestration**: LangGraph (stateful agentic graph)
- **LLM**: Google Gemini via `langchain-google-genai`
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
├── AGENTS.md               # LangGraph nodes and agent responsibilities
├── TASKS.md                # Build progress tracker
├── docs/
│   └── module4.md          # Full Module 4 spec
├── config/
│   └── settings.py         # Pydantic settings (env vars)
├── src/
│   ├── state/
│   │   └── sdlc_state.py   # LangGraph shared state schema
│   ├── agents/
│   │   ├── jira_agent.py   # Fetch epics/stories, update JIRA status
│   │   ├── validator_agent.py  # Validate story completeness
│   │   ├── code_agent.py   # Read files, apply code changes
│   │   ├── test_agent.py   # Run pytest, parse results
│   │   └── git_agent.py    # Stage, commit, push, map to ticket
│   ├── tools/
│   │   ├── jira_tool.py    # LangChain @tool wrappers for JIRA
│   │   ├── git_tool.py     # LangChain @tool wrappers for Git
│   │   ├── filesystem_tool.py  # LangChain @tool wrappers for file I/O
│   │   └── db_tool.py      # LangChain @tool wrappers for Alembic/SQLAlchemy
│   └── graph.py            # LangGraph graph definition and compilation
├── main.py                 # Typer CLI entry point
└── tests/
    ├── test_validator.py
    ├── test_jira_tool.py
    └── test_git_tool.py
```

## Environment Variables (required in .env)
```
GEMINI_API_KEY=
JIRA_URL=https://yourproject.atlassian.net
JIRA_USER=your@email.com
JIRA_TOKEN=your_api_token
GIT_REPO_PATH=/path/to/target/repo
DB_URL=postgresql://user:pass@localhost:5432/dbname
```

## How to Run
```bash
# Install dependencies
pip install -e ".[dev]"

# Run the full SDLC pipeline for an Epic
sdlc run --epic EPIC-123

# Run tests
pytest

# Lint
ruff check src/
```

## Key Conventions
- All LangGraph nodes are async functions: `async def node_name(state: SDLCState) -> SDLCState`
- Tools are decorated with `@tool` from `langchain_core.tools`
- Settings are always loaded via `config/settings.py`, never hardcoded
- All secrets come from `.env`, never committed
- Gemini model: `gemini-2.0-flash` (default), configurable via env
- Use `loguru` for all logging, not `print`
- Errors in nodes update `state["error"]` and route to END or retry

## Graph Flow Summary
```
fetch_stories → validate_story → execute_code → run_tests → sync_git → update_jira → END
                     |                |
                  (invalid)        (fail)
                     |                |
                    END           execute_code (retry, max 2)
```

## Build Status
See `TASKS.md` for current progress.
