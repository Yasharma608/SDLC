# ARCHITECTURE.md — Automated SDLC Module

## System Overview

```
[Plain English Problem]
        |
        v
+--------------------+       +------------------+
|  AI Backlog Planner|       |   JIRA (SDK)     |
|  (planner_agent)   | ----> |  Creates Epics + |
|  Claude API        |       |  Stories in JIRA |
+--------------------+       +------------------+
                                      |
                                      v  (existing stories picked up here)
+------------------+       +----------------------+       +------------------+
|   JIRA (SDK)     | ----> |   Async Pipeline     | ----> |   Git (GitPython)|
|  Epics & Stories |       |  (src/pipeline.py)   |       |  Commit + Push   |
+------------------+       +----------------------+       +------------------+
                                      |
                    +-----------------+-----------------+
                    |                                   |
          +---------+----------+             +----------+---------+
          |   Claude API       |             |  Claude Code SDK   |
          | (anthropic SDK)    |             | (claude-code-sdk)  |
          | Story Validation   |             | Agentic Code Exec  |
          +--------------------+             +--------------------+
                                                       |
                                         +-------------+-------------+
                                         |             |             |
                                   +-----+----+  +-----+----+  +----+------+
                                   | File I/O |  |  Bash    |  | Database  |
                                   | R/W/Edit |  | pytest   |  | Alembic   |
                                   +----------+  +----------+  +-----------+
```

## Data Flow

### Upstream: AI Backlog Planner (`sdlc plan`)

```
0. sdlc plan --problem "..." --project PROJ
        |
        v
0a. [generate_backlog]         — src/agents/planner_agent.py
    - Claude API decomposes problem into 3–7 Epics, 2–5 Stories each
    - Returns structured JSON: { project_title, summary, epics[] }
    - --dry-run: print preview table and exit here
        |
        v (live run)
0b. [create_backlog_in_jira]   — src/agents/planner_agent.py
    - Calls create_epic() + create_story() from jira_tool for each item
    - Returns counts and created keys
        |
        v
   JIRA now contains epics + stories → ready for sdlc run
```

---

### Downstream: SDLC Pipeline (`sdlc run`)

```
1. CLI triggers pipeline with Epic ID
        |
        v
2. [fetch_stories node]        — src/agents/jira_agent.py
   - Calls JIRA API to fetch Epic
   - Retrieves all child User Stories
   - Filters out already-Done stories
   - Stores list in SDLCState, sets current_story to first pending
        |
        v (no stories → END)
3. [validate_story node]       — src/agents/validator_agent.py
   - Claude API evaluates the story for completeness:
     * Has a clear description?
     * Has defined acceptance criteria?
     * Is scope bounded and implementable?
   - Returns JSON: { valid, reason, missing[] }
   - If invalid → END with reason
   - If valid → continue
        |
        v (invalid → END)
4. [execute_code node]         — src/agents/code_agent.py
   - Spawns a Claude Code SDK sub-agent in the target repository
   - Agent autonomously:
     * Lists directory to understand project structure
     * Reads relevant existing files
     * Writes/edits files to implement the story
     * Runs tests to self-verify (python -m pytest)
   - Pipeline detects changed files via git status after agent exits
   - Stores changed file list in SDLCState
        |
        v
5. [run_tests node]            — src/agents/test_agent.py
   - Runs pytest against the full test suite
   - Parses stdout for pass/fail counts and error details
   - If fail + retries remaining → back to execute_code with error context
   - If pass → continue
        |
        v (fail + retries exhausted → END)
6. [sync_git node]             — src/agents/git_agent.py
   - Creates a feature branch: feature/{story-id}-{story-slug}
   - Stages all changed files
   - Creates commit: "[STORY-ID] story title"
   - Pushes branch to remote
   - Stores commit SHA and branch name in SDLCState
        |
        v
7. [update_jira node]          — src/agents/jira_agent.py
   - Transitions JIRA ticket status to "Done"
   - Adds comment with commit SHA, branch, and test results summary
        |
        v
8. END
```

## Pipeline State (SDLCState)

| Field | Type | Set By |
|-------|------|--------|
| `epic_id` | str | CLI input |
| `stories` | list[StoryDict] | fetch_stories |
| `current_story` | StoryDict \| None | fetch_stories |
| `validation_result` | ValidationResult \| None | validate_story |
| `changed_files` | list[str] | execute_code (via git status) |
| `retry_count` | int | run_tests (incremented on failure) |
| `test_results` | TestResults \| None | run_tests |
| `commit_sha` | str | sync_git |
| `branch_name` | str | sync_git |
| `jira_status` | str | update_jira |
| `error` | str | any node on failure |
| `metadata` | dict | catch-all for extras |

## Claude Usage Map

| Function / Node | Claude Component | Purpose |
|----------------|-----------------|---------|
| `generate_backlog` | Claude API (`anthropic.AsyncAnthropic`) | Decompose problem statement → structured epics + stories JSON |
| `validate_story` | Claude API (`anthropic.AsyncAnthropic`) | Evaluate story completeness, return structured JSON |
| `execute_code` | Claude Code SDK (`claude_code_sdk.query`) | Agentic implementation — reads/writes/runs code in the target repo |
| All others | — | Pure Python, no LLM needed |

## Tool Layer

Tools are plain Python functions in `src/tools/`. They are called directly by agent nodes (no framework decorators).

| Module | Functions | Used By |
|--------|-----------|---------|
| `jira_tool.py` | `fetch_epic`, `fetch_stories`, `update_status`, `add_comment`, `create_epic`, `create_story` | jira_agent, planner_agent |
| `git_tool.py` | `get_current_branch`, `create_branch`, `stage_files`, `create_commit`, `push_branch` | git_agent |
| `filesystem_tool.py` | `read_file`, `write_file`, `list_directory`, `file_exists`, `run_command` | test_agent; also available to Claude Code sub-agent |
| `db_tool.py` | `get_schema_info`, `run_migration`, `execute_sql` | Claude Code sub-agent calls these when schema changes are needed |

## Retry Logic

```
execute_code
     |
     v
run_tests ──── passed ──────────────────► sync_git
     |
  failed
     |
  retry_count < max_retries (default: 2)?
     |
    YES ── inject test errors into prompt ──► execute_code
     |
    NO ──────────────────────────────────► END (failure)
```

On retry, the full test failure output is injected into the Claude Code agent's prompt so it can self-correct.

## Folder Responsibilities

```
src/state/       — Shared state schema (SDLCState TypedDict + sub-types)
src/tools/       — Plain Python wrappers around JIRA, Git, filesystem, DB
src/agents/      — Async functions: planner_agent (new) + 6 pipeline nodes
src/pipeline.py  — Pipeline runner: sequences nodes, handles routing + retry
src/graph.py     — Backward-compat shim (wraps pipeline.py)
config/          — Pydantic Settings, loaded once at startup
main.py          — Typer CLI (sdlc plan, sdlc run, sdlc validate, sdlc create-story)
tests/           — Unit tests for tools and agents (55 tests total)
```

## Key Design Decisions

1. **Claude API for validation, Claude Code SDK for execution** — Validation is a simple prompt → JSON task suited to the messages API. Code execution is a complex multi-step agentic task; Claude Code's built-in file/bash tools are more capable and reliable than manually wiring tool schemas.

2. **Custom async pipeline instead of LangGraph** — The flow is a linear sequence with two conditional exits. A simple `async def run_pipeline()` is easier to read, debug, and test than a graph framework. LangGraph added heavy dependencies for no architectural benefit here.

3. **Tools are plain Python functions** — Removing the `@tool` decorator (LangChain) makes tools independently testable, importable, and usable by any layer — including the Claude Code sub-agent running in the repo context.

4. **State is the single source of truth** — All data passes through `SDLCState`. No global variables, no side-channel communication between nodes.

5. **Git operations owned by the pipeline** — The Claude Code sub-agent is explicitly told not to run git commands. Staging, branching, committing, and pushing are handled by `sync_git_node` so they are always predictable and auditable.

6. **Alembic for schema sync** — Database changes are tracked as migrations, not raw SQL, to keep schema history auditable and reversible.
