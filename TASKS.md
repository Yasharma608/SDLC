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

### Phase 3: Tools (Plain Python Functions)
- [x] `src/tools/jira_tool.py` — JIRA API functions
- [x] `src/tools/git_tool.py` — Git functions
- [x] `src/tools/filesystem_tool.py` — File I/O functions
- [x] `src/tools/db_tool.py` — Alembic/DB functions

### Phase 4: Agents (Pipeline Nodes)
- [x] `src/agents/jira_agent.py` — fetch_stories_node + update_jira_node
- [x] `src/agents/validator_agent.py` — validate_story_node (Claude API)
- [x] `src/agents/code_agent.py` — execute_code_node (Claude Code SDK)
- [x] `src/agents/test_agent.py` — run_tests_node
- [x] `src/agents/git_agent.py` — sync_git_node

### Phase 5: Pipeline Assembly
- [x] `src/pipeline.py` — async pipeline runner with conditional routing + retry loop
- [x] `src/graph.py` — backward-compat shim wrapping pipeline.py

### Phase 6: CLI Entry Point
- [x] `main.py` — Typer CLI (`sdlc run --epic EPIC-123`, `sdlc validate --epic EPIC-123`)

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

### Phase 9: AI Backlog Planner (upstream step)
- [x] `src/agents/planner_agent.py` — `generate_backlog()` + `create_backlog_in_jira()`
- [x] `main.py` — `plan` command + `_print_backlog_table()` helper
- [x] `tests/test_planner_agent.py` — 7 tests (Claude API, JIRA creation, CLI dry-run)

---

## Notes
- Build order: Phase 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9
- Each phase depends on the previous
- Tools (Phase 3) can be built in parallel with each other
- Agents (Phase 4) depend on tools being complete
- LLM used in 3 places: Claude API (validate_story, generate_backlog), Claude Code SDK (execute_code)
- Phase 9 is a standalone upstream step — does not touch the existing run/validate/create-story pipeline
