# Module 4: Automated SDLC — Full Specification

## Purpose
Automate the full development lifecycle for a single JIRA Epic: from fetching requirements, validating stories, executing code changes, running tests, committing to Git, and closing the ticket — with zero manual intervention.

---

## The Flow

### 1. Requirement Interpretation
- Fetch Epics from JIRA project management tool
- Break Epics down into User Stories
- Validate each story for completeness before execution begins using Claude API

### 2. Execution (Agentic Loop — Claude Code SDK)
- A Claude Code sub-agent is spawned inside the target repository
- The agent autonomously reads existing project files using built-in tools (Read, Write, Edit, Bash, Glob, Grep)
- Applies necessary code changes or creates new modules
- Handles database schema changes if the story requires new/modified tables
- Self-verifies by running tests before handing control back to the pipeline

### 3. Automated Verification
- Pipeline runs pytest independently to verify new/modified code
- Ensures tests pass before proceeding to Git sync
- Retries code execution up to 2 times if tests fail (with failure context fed back to Claude Code)

### 4. Sync & Close
- Performs automated Git commit and push to a feature branch
- Maps commit messages to JIRA ticket IDs
- Updates JIRA ticket status to "Done"
- Adds a comment to the ticket with commit SHA, branch name, and test summary

---

## Backend Functioning

### 1. Project Management Integration
- Connects to JIRA via REST API using `jira` Python SDK
- Fetches epics and child user stories
- Updates story status based on pipeline progress
- Adds automated comments at key milestones

### 2. Story Validation Logic
- Claude API (`anthropic` SDK) evaluates story for:
  - Clear description
  - Defined acceptance criteria
  - Bounded, implementable scope
- Returns structured JSON: `{valid, reason, missing}`
- Pipeline halts and reports missing fields if invalid

### 3. Code Execution Logic (Claude Code SDK)
- Claude Code sub-agent (`claude-code-sdk`) is spawned in the target repository
- Agent uses built-in tools to list files, read existing code, write/edit files
- Implements exactly what the story requires — no more, no less
- Runs `pytest` as self-verification before returning control to the pipeline
- Pipeline detects changed files via `git status` after agent finishes
- On retry, the full test failure output is injected into the agent's prompt so it can self-correct

### 4. Automated Test Execution
- Pipeline independently runs `pytest` as a subprocess
- Parses output for pass/fail counts and error messages
- Feeds failure context back to Claude Code agent on retry
- Max 2 retries before pipeline marks story as failed

### 5. Version Control Integration
- Uses GitPython for all Git operations
- Stages only the files changed during execution (detected via `git status`)
- Commit message format: `[STORY-ID] Story Title`
- Pushes to feature branch, not directly to main
- Git operations are fully owned by the pipeline — Claude Code agent does not run git commands

### 6. Workflow Automation
- On successful test + git push:
  - Transitions JIRA ticket to "Done" via workflow transition API
  - Adds detailed comment to ticket with commit SHA and test summary
- On failure:
  - Pipeline stops and logs the error
  - JIRA ticket remains in its current status for manual review

### 7. Schema Synchronization
- If the story requires DB changes, the Claude Code agent calls `run_migration` via Alembic
- Migration files are committed alongside application code
- Ensures DB schema stays aligned with code at all times

---

## MCP Integrations

### JIRA MCP
| Function | Used In |
|----------|---------|
| Fetch Epic | `fetch_stories_node` |
| Fetch Stories | `fetch_stories_node` |
| Update Status | `update_jira_node` |
| Add Comment | `update_jira_node` |
| Transition Ticket | `update_jira_node` |

### Git MCP
| Function | Used In |
|----------|---------|
| Stage Files | `sync_git_node` |
| Create Commit | `sync_git_node` |
| Push Branch | `sync_git_node` |
| Detect Changed Files | `execute_code_node` (post-agent via `git status`) |

### File System MCP (via Claude Code SDK built-in tools)
| Function | Used In |
|----------|---------|
| List Directory | Claude Code sub-agent in `execute_code_node` |
| Read File | Claude Code sub-agent in `execute_code_node` |
| Write / Edit File | Claude Code sub-agent in `execute_code_node` |
| Bash (pytest, etc.) | Claude Code sub-agent in `execute_code_node` |

### Database MCP
| Function | Used In |
|----------|---------|
| Run Migration | Claude Code sub-agent (calls `db_tool.run_migration`) |
| Check Schema | Claude Code sub-agent (calls `db_tool.get_schema_info`) |

---

## Pipeline State Machine

```
IDLE
  |
  | (epic_id provided)
  v
FETCHING_STORIES
  |
  | (stories loaded)
  v
VALIDATING_STORY
  |              \
  | (valid)       \ (invalid)
  v                v
EXECUTING_CODE    END (validation_failed)
  |  ← Claude Code sub-agent runs here
  v
RUNNING_TESTS
  |              \              \
  | (pass)        \ (fail,       \ (fail,
  v                \ retry<2)     \ retry>=2)
SYNCING_GIT        v              v
  |           EXECUTING_CODE    END (test_failed)
  v           (with context injected)
UPDATING_JIRA
  |
  v
END (success)
```

---

## Configuration Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key (for Claude API + Claude Code SDK) |
| `CLAUDE_MODEL` | No | Claude model ID (default: `claude-sonnet-4-6`) |
| `JIRA_URL` | Yes | JIRA instance URL |
| `JIRA_USER` | Yes | JIRA user email |
| `JIRA_TOKEN` | Yes | JIRA API token |
| `GIT_REPO_PATH` | Yes | Absolute path to target git repository |
| `GIT_BRANCH_PREFIX` | No | Branch prefix (default: `feature/`) |
| `DB_URL` | No | Database URL for schema sync (PostgreSQL) |
| `MAX_CODE_RETRIES` | No | Max code execution retries on test failure (default: `2`) |
| `LOG_LEVEL` | No | Logging level (default: `INFO`) |

---

## Prerequisites

Before running, ensure the following are installed:

```bash
# 1. Claude Code CLI (required by claude-code-sdk)
npm install -g @anthropic-ai/claude-code

# 2. Python dependencies
pip install -e ".[dev]"
```
