# TASKS.md — Build Progress Tracker

## Module 4: Automated SDLC Pipeline

### Phase 1: Foundation
- [x] `pyproject.toml` — dependencies defined
- [x] `CLAUDE.md` — Claude Code instructions
- [x] `ARCHITECTURE.md` — system design
- [x] `AGENTS.md` — node responsibilities
- [x] `TASKS.md` — this file
- [x] `docs/module4.md` — full spec
- [x] `.env.example` — environment variable template
- [x] `config/settings.py` — Pydantic settings model

### Phase 2: State Schema
- [x] `src/state/sdlc_state.py` — SDLCState TypedDict

### Phase 3: Tools (MCP Wrappers)
- [x] `src/tools/jira_tool.py` — JIRA API tools
- [x] `src/tools/git_tool.py` — Git tools
- [x] `src/tools/filesystem_tool.py` — File I/O tools
- [x] `src/tools/db_tool.py` — Alembic/DB tools

### Phase 4: Agents (LangGraph Nodes)
- [x] `src/agents/jira_agent.py` — fetch_stories + update_jira nodes
- [x] `src/agents/validator_agent.py` — validate_story node
- [x] `src/agents/code_agent.py` — execute_code node
- [x] `src/agents/test_agent.py` — run_tests node
- [x] `src/agents/git_agent.py` — sync_git node

### Phase 5: Graph Assembly
- [x] `src/graph.py` — LangGraph graph with nodes + edges + conditionals

### Phase 6: CLI Entry Point
- [x] `main.py` — Typer CLI (`sdlc run --epic EPIC-123`)

### Phase 7: Tests
- [x] `tests/test_validator.py`
- [x] `tests/test_jira_tool.py`
- [x] `tests/test_git_tool.py`
- [x] `tests/test_code_agent.py`
- [x] `tests/test_graph.py`

### Phase 8: Integration & Polish
- [x] End-to-end dry run test
- [x] Error handling hardening
- [x] Logging review
- [x] README.md

---

## Notes
- Build order: Phase 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8
- Each phase depends on the previous
- Tools (Phase 3) can be built in parallel with each other
- Agents (Phase 4) depend on tools being complete
