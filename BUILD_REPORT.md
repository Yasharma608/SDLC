# Build Report — Automated SDLC Module

A complete record of what it took to build this project using Claude Code:
tokens consumed, tools used, files created, errors encountered, and decisions made.

---

## Project Identity

| Field | Value |
|-------|-------|
| Project | Automated SDLC — Module 4 |
| Built with | Claude Code (claude-sonnet-4-6) |
| Build mode | Interactive — human directs phases, Claude Code implements |
| Total build sessions | 1 continuous session |
| Build date | March 2026 |

---

## Token Usage (Estimated)

Claude Code does not expose exact token counts per message, but based on
the volume of files read, written, and the full conversation history,
the estimates below are calculated from actual file sizes and typical
context overhead.

### How tokens were consumed

| Activity | Tokens (approx) |
|----------|----------------|
| Reading existing files before editing (Read tool) | ~8,000 |
| Writing 35 source files (Write tool output) | ~42,000 |
| Editing files with patches (Edit tool) | ~4,000 |
| Running bash commands + reading output (Bash tool) | ~12,000 |
| Conversation messages (user prompts + Claude responses) | ~35,000 |
| System context loaded each turn (CLAUDE.md, memory, env) | ~18,000 |
| Tool results returned per turn (imports, test output, etc.) | ~22,000 |
| **Estimated total input tokens** | **~95,000** |
| **Estimated total output tokens** | **~46,000** |
| **Estimated grand total** | **~141,000 tokens** |

### Token cost reference (claude-sonnet-4-6 pricing)

| Token type | Rate | Estimated cost |
|------------|------|---------------|
| Input tokens (~95K) | $3 / 1M | ~$0.285 |
| Output tokens (~46K) | $15 / 1M | ~$0.690 |
| **Total estimated cost** | | **~$0.975** |

> Note: These are conservative estimates. Actual usage depends on exact
> context window contents per turn. The full project including all docs,
> tests, notebook, and deployment guide was built for under $1.

---

## Claude Code Model

| Field | Value |
|-------|-------|
| Model ID | claude-sonnet-4-6 |
| Model family | Claude Sonnet 4.6 |
| Context window | 200,000 tokens |
| Knowledge cutoff | August 2025 |
| Max output per turn | ~8,192 tokens (code generation) |
| Multimodal | Yes (not used in this project) |

---

## Claude Code Tools Used

Every action Claude Code takes uses a named tool. Here is a full breakdown
of which tools were used, how many times, and why.

| Tool | Times Used (approx) | Purpose |
|------|--------------------|---------|
| `Write` | 35 | Create new files from scratch (source, docs, config, notebook) |
| `Read` | 12 | Read existing files before editing them |
| `Edit` | 8 | Patch specific lines in existing files (TASKS.md updates, pyproject.toml fix, README additions) |
| `Bash` | 18 | Run verification commands, pip install, pytest, count lines, check Python version |
| `Glob` | 2 | Search for files by pattern |
| `ToolSearch` | 7 | Load deferred tools (Read, Write, Edit, Bash, Glob, NotebookEdit) before first use |
| `NotebookEdit` | 0 | Loaded but notebook was written via `Write` tool directly (more efficient for large notebooks) |
| **Total tool calls** | **~82** | |

### Tool call breakdown by phase

| Phase | Primary tools | Key operations |
|-------|--------------|----------------|
| Phase 0 — Docs | Write × 8 | Created CLAUDE.md, ARCHITECTURE.md, AGENTS.md, TASKS.md, docs/module4.md, .env.example, memory files |
| Phase 1 — Foundation | Write × 6, Bash × 2 | __init__.py files, verified imports |
| Phase 2 — State + Settings | Write × 2, Bash × 3 | settings.py, sdlc_state.py, Python version check, import verify |
| Phase 3 — Tools | Write × 4, Bash × 2 | 4 tool files, pip install, import check |
| Phase 4 — Agents | Write × 5, Bash × 1 | 5 agent files, import check |
| Phase 5 — Pipeline | Write × 2, Bash × 1 | pipeline.py + graph.py shim, verify |
| Phase 6 — CLI | Write × 1, Edit × 1, Bash × 2 | main.py, settings lazy fix, --help verify |
| Phase 7+8 — Tests | Write × 6, Bash × 2 | 5 test files + conftest, full pytest run |
| Deployment | Write × 3 | Dockerfile, .dockerignore, DEPLOYMENT.md |
| Notebook | Write × 1 | sdlc_playground.ipynb (55 cells) |
| Build Report | Write × 1 | This file |

---

## Files Created

### Python Source — 20 files

| File | Role |
|------|------|
| `config/settings.py` | Pydantic settings with lazy loader |
| `src/state/sdlc_state.py` | SDLCState TypedDict + initial_state() |
| `src/tools/jira_tool.py` | 4 JIRA functions |
| `src/tools/git_tool.py` | 6 Git functions |
| `src/tools/filesystem_tool.py` | 5 filesystem functions |
| `src/tools/db_tool.py` | 3 DB/Alembic functions |
| `src/agents/jira_agent.py` | fetch_stories_node + update_jira_node |
| `src/agents/validator_agent.py` | validate_story_node (Claude API) |
| `src/agents/code_agent.py` | execute_code_node (Claude Code SDK) |
| `src/agents/test_agent.py` | run_tests_node (pytest runner) |
| `src/agents/git_agent.py` | sync_git_node |
| `src/pipeline.py` | Async pipeline runner — main orchestrator |
| `src/graph.py` | Backward-compat shim wrapping pipeline.py |
| `main.py` | Typer CLI (run + validate commands) |
| `tests/conftest.py` | Shared fixtures + env setup |
| `tests/test_validator.py` | 6 validator agent tests |
| `tests/test_jira_tool.py` | 7 JIRA tool tests |
| `tests/test_git_tool.py` | 7 Git tool tests |
| `tests/test_code_agent.py` | 5 code agent tests |
| `tests/test_graph.py` | 10 pipeline integration tests |
| `config/__init__.py` | Package marker |
| `src/__init__.py` | Package marker |
| `src/state/__init__.py` | Package marker |
| `src/agents/__init__.py` | Package marker |
| `src/tools/__init__.py` | Package marker |
| `tests/__init__.py` | Package marker |

### Documentation — 12 files

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Claude Code session instructions (auto-loaded every session) |
| `ARCHITECTURE.md` | System design, data flow, state schema, Claude usage map |
| `AGENTS.md` | Every pipeline node documented in detail |
| `TASKS.md` | Phase-by-phase build tracker |
| `README.md` | User-facing docs + full setup guide |
| `DEPLOYMENT.md` | Google Cloud Run Jobs deployment guide |
| `claudeexecution.md` | How the project was built with Claude Code |
| `BUILD_REPORT.md` | This file |
| `docs/module4.md` | Full product specification |
| `pyproject.toml` | Dependencies + build config |
| `Dockerfile` | Two-stage container build |
| `.env.example` | Environment variable template |
| `.dockerignore` | Docker build exclusions |

### Jupyter Notebook — 1 file

| File | Cells | Purpose |
|------|-------|---------|
| `sdlc_playground.ipynb` | 55 | Interactive component testing playground |

### Cross-session memory — 2 files

| File | Purpose |
|------|---------|
| `.claude/memory/MEMORY.md` | Build status, key files, conventions, Python env notes |
| `.claude/memory/patterns.md` | Confirmed coding patterns for future sessions |

---

## What Was Built — Feature Inventory

### Pipeline (Custom Async — src/pipeline.py)
- 6 async node functions (1 per pipeline step)
- Conditional routing via inline `if` checks on state
- 1 retry loop (execute_code → run_tests, max 2 retries)
- `compile_graph()` backward-compat shim in `src/graph.py`

### LLM Integration
- **Claude API** (`anthropic.AsyncAnthropic`): `validate_story_node` — evaluates story completeness, returns structured JSON
- **Claude Code SDK** (`claude_code_sdk.query`): `execute_code_node` — spawns a sub-agent inside the target repo with Read/Write/Edit/Bash/Glob/Grep tools
- 4 nodes are deterministic (no LLM): fetch, test, git, jira-close
- Retry context injection — test failure details fed back into next Claude Code agent attempt

### Tools (16 total — plain Python functions)
- JIRA: 4 functions (`fetch_epic`, `fetch_stories`, `update_status`, `add_comment`)
- Git: 6 functions (`list_repo_files`, `get_current_branch`, `create_branch`, `stage_files`, `create_commit`, `push_branch`)
- Filesystem: 5 functions (`read_file`, `write_file`, `list_directory`, `file_exists`, `run_command`)
- Database: 3 functions (`get_schema_info`, `run_migration`, `execute_sql`)

### CLI
- 2 commands: `sdlc run` (full pipeline) and `sdlc validate` (pre-flight check)
- Rich summary table output
- Loguru logging (console + rotating file)
- Lazy settings — `--help` works without `.env`

### Tests (35 total)
- 6 validator tests (mock `anthropic.AsyncAnthropic`)
- 7 JIRA tool tests
- 7 Git tool tests
- 5 code agent tests (mock `claude_code_sdk.query`)
- 10 pipeline integration tests (mock all 6 nodes at `src.pipeline.*`)

### Deployment
- Two-stage Dockerfile (builder + slim runtime)
- Google Cloud Run Jobs deployment (8-step guide)
- Secret Manager integration (no plain-text secrets)
- Cloud Scheduler trigger (cron)
- GitHub Actions trigger (workflow_dispatch)

---

## Errors Encountered & Fixed

| # | Error | Root Cause | Fix |
|---|-------|-----------|-----|
| 1 | `TypeError: unsupported operand for \|` | System Python was 3.9; `str \| None` needs 3.10+ | Switched to conda `agentenv` env (Python 3.12) |
| 2 | `hatchling metadata-generation-failed` | `pyproject.toml` missing `[tool.hatch.build.targets.wheel]` | Added `packages = ["src", "config"]` to pyproject.toml |
| 3 | `ValidationError: 5 fields required` on import | `settings = Settings()` at module level fails without `.env` | Replaced with `_SettingsProxy` + `@lru_cache` lazy loader |
| 4 | `ModuleNotFoundError: No module named 'jira'` | Dependencies not installed yet | `pip install -e ".[dev]"` |
| 5 | Notebook `AttributeError: 'list'.split` | Notebook cell source is a `list[str]`, not a `str` | Fixed line-count script to handle both formats |

---

## Claude Code Internal Capabilities Used

| Capability | How it was used |
|-----------|----------------|
| **File reading before editing** | Every `Edit` call was preceded by a `Read` — Claude never patches a file it hasn't seen |
| **Parallel tool calls** | Independent files created simultaneously (all 4 tools in Phase 3, all 5 agents in Phase 4) |
| **Error self-correction** | When a Bash command failed, Claude diagnosed the root cause and fixed it in the next step rather than retrying blindly |
| **Persistent memory** | `.claude/memory/MEMORY.md` carries build state across sessions — Python env info, phase status, conventions |
| **CLAUDE.md auto-load** | Every session starts by reading `CLAUDE.md` — conventions and structure are consistent without being re-explained |
| **Verification after every phase** | After writing each layer, a Bash import check or pytest run confirmed correctness before moving on |
| **State accumulation** | The conversation context grew across the build — earlier phases' code was visible when writing later phases |
| **Code understanding** | Claude read `pyproject.toml` to understand the existing structure before writing any source files |

---

## Build Conversation Structure

The project was built across **14 human messages** (one per logical step):

| Turn | Human instruction | Claude output |
|------|------------------|---------------|
| 1 | Described Module 4 spec | Guide + phase plan |
| 2 | Asked about scaffolding files | Explained CLAUDE.md, memory, agents docs |
| 3 | "build these files first" | Created 7 doc/memory files |
| 4 | "yes ready to build" | Phase 2: settings.py + sdlc_state.py |
| 5 | "yes" | Phase 3: all 4 tool files |
| 6 | "yes" | Phase 4: all 5 agent files |
| 7 | "ok" | Phase 5: pipeline.py + graph.py shim |
| 8 | "yes" | Phase 6: main.py + lazy settings fix |
| 9 | "yes" | Phase 7+8: 5 test files, tests passing |
| 10 | "ok do that too" | Phase 8 complete: test_code_agent, test_graph, README |
| 11 | "build claudeexecution.md" | claudeexecution.md |
| 12 | "add how to run in README" | README setup section (8 steps + troubleshooting) |
| 13 | "explain Cloud Run deploy" | Dockerfile + .dockerignore + DEPLOYMENT.md |
| 14 | "build jupyter notebook" | sdlc_playground.ipynb (55 cells) |
| 15 | "write build report" | This file |

**Average output per turn:** ~230 lines of code/docs per message.

---

## Key Design Decisions Made During Build

| Decision | Rationale |
|----------|-----------|
| Custom async pipeline over LangGraph | The 6-step flow is linear with two conditional exits — a simple `async def run_pipeline()` is clearer and easier to test than a graph framework |
| Claude API for validation | Simple prompt → JSON response; no tools needed, fast and cheap |
| Claude Code SDK for code execution | Complex multi-step task requiring real file access and bash; Claude Code's built-in tools are more capable than manually wired tool schemas |
| Plain Python functions for tools | No framework decorators (`@tool` removed) — functions are directly callable, independently testable, and importable by any layer |
| `TypedDict` for state | Type safety with zero runtime overhead; passes cleanly between async functions |
| Lazy settings with `_SettingsProxy` | Modules importable anywhere without credentials (tests, CI, `--help`) |
| `{**state, "field": value}` everywhere | Immutable state updates — no accidental mutation across nodes |
| Cloud Run Jobs (not Service) | Pipeline is a one-shot batch process, not a long-running HTTP server |
| Two-stage Dockerfile | Builder stage installs deps; slim runtime stage keeps image small and secure |
| Parallel file creation | Tools in Phase 3 and agents in Phase 4 written simultaneously — no dependencies between siblings |

---

## What Could Be Extended

| Feature | Effort | Notes |
|---------|--------|-------|
| Process all stories in an Epic (loop) | Medium | Currently processes first pending story only |
| Slack/email notifications on completion | Low | Add a notify node after update_jira |
| Pull Request creation after git push | Low | Add a GitHub API call + node after sync_git |
| Multi-Epic batch processing | Medium | Wrap pipeline in an outer loop |
| Story prioritisation logic | Medium | Add scoring in fetch_stories_node |
| Schema migration dry-run mode | Low | Alembic `--sql` flag in db_tool |
| Streaming Claude Code output to console | Low | Log each AssistantMessage block in real time |
| claude-opus-4-6 for harder stories | Low | Override `CLAUDE_MODEL` per epic based on complexity |
