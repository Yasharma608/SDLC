# ARCHITECTURE.md — Automated SDLC Module

## System Overview

```
+------------------+       +-------------------+       +------------------+
|   JIRA (MCP)     | ----> |  LangGraph Graph  | ----> |   Git (MCP)      |
|  Epics & Stories |       |  (Orchestrator)   |       |  Commit + Push   |
+------------------+       +-------------------+       +------------------+
                                    |
                    +---------------+---------------+
                    |               |               |
             +------+------+  +-----+------+  +----+-------+
             |  Gemini LLM |  | File System|  |  Database  |
             |  (Reasoning)|  |  (MCP/IO)  |  |  (Alembic) |
             +-------------+  +------------+  +------------+
```

## Data Flow

```
1. CLI triggers pipeline with Epic ID
        |
        v
2. [fetch_stories node]
   - Calls JIRA API to fetch Epic
   - Breaks Epic into User Stories
   - Stores stories list in SDLCState
        |
        v
3. [validate_story node]
   - Gemini LLM checks story for completeness:
     * Has acceptance criteria?
     * Has clear description?
     * Is scope well-defined?
   - If invalid → transition to END with error
   - If valid → continue
        |
        v
4. [execute_code node]
   - Gemini LLM reads existing project files
   - Determines what to create/modify
   - Applies changes via filesystem tools
   - Stores list of changed files in SDLCState
        |
        v
5. [run_tests node]
   - Executes pytest against changed code
   - Parses pass/fail results
   - If fail → retry execute_code (max 2 retries)
   - If pass → continue
        |
        v
6. [sync_git node]
   - Stages changed files
   - Creates commit with message: "[EPIC-123] story title"
   - Maps commit SHA to JIRA ticket
   - Pushes to remote branch
        |
        v
7. [update_jira node]
   - Transitions JIRA ticket status to "Done"
   - Adds comment with commit SHA and test results summary
        |
        v
8. END
```

## LangGraph State (SDLCState)

| Field | Type | Description |
|-------|------|-------------|
| `epic_id` | str | JIRA Epic ID being processed |
| `stories` | list[dict] | All stories fetched from Epic |
| `current_story` | dict | Story currently being executed |
| `validation_result` | dict | Result of story validation |
| `changed_files` | list[str] | Files modified during execution |
| `test_results` | dict | pytest output summary |
| `commit_sha` | str | Git commit SHA after push |
| `retry_count` | int | Code execution retry counter |
| `error` | str | Error message if any node fails |
| `jira_status` | str | Final JIRA ticket status |

## MCP Integration Map

| MCP | Tools Used | Nodes That Use It |
|-----|-----------|-------------------|
| JIRA | fetch_epic, fetch_stories, update_status, add_comment | fetch_stories, update_jira |
| Git | read_repo, stage_files, create_commit, push_branch | execute_code (read), sync_git |
| File System | read_file, write_file, list_directory | execute_code |
| Database | run_migration, check_schema | execute_code (if schema change needed) |

## Retry Logic

```
execute_code → run_tests → PASS → sync_git
                    |
                   FAIL
                    |
              retry_count < 2?
                  YES → execute_code (with error context)
                  NO  → END (with failure status)
```

## Folder Responsibilities

```
src/state/       — Shared state schema (SDLCState TypedDict)
src/tools/       — Thin wrappers around external APIs (@tool decorated)
src/agents/      — LangGraph node functions (use tools + Gemini)
src/graph.py     — Graph assembly: nodes + edges + conditions
config/          — Settings (Pydantic), loaded once at startup
main.py          — CLI entry point (Typer)
tests/           — Unit tests for tools and agents
```

## Key Design Decisions

1. **LangGraph over raw loops** — Gives us checkpointing, retry edges, and state persistence out of the box.
2. **Gemini as reasoning LLM** — Used only where reasoning is needed (validation, code generation). Not used for mechanical API calls.
3. **Tools are thin wrappers** — Tools do one thing. Agents compose tools. This keeps tools testable in isolation.
4. **State is the single source of truth** — All data passes through `SDLCState`. No global variables.
5. **Alembic for schema sync** — Database changes are tracked as migrations, not raw SQL, to keep schema auditable.
