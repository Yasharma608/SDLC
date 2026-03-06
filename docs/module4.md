# Module 4: Automated SDLC — Full Specification

## Purpose
Automate the full development lifecycle for a single JIRA Epic: from fetching requirements, generating code, running tests, committing to Git, and closing the ticket — with zero manual intervention.

---

## The Flow

### 1. Requirement Interpretation
- Fetch Epics from JIRA project management tool
- Break Epics down into User Stories
- Validate each story for completeness before execution begins

### 2. Execution (Agentic Loop)
- Using LangGraph + Gemini, the system reads existing project files
- Applies necessary code changes or creates new modules
- Handles database schema changes if the story requires new/modified tables

### 3. Automated Verification
- Automatically runs pytest to verify new/modified code
- Ensures tests pass before proceeding to Git sync
- Retries code generation up to 2 times if tests fail (with failure context fed back to LLM)

### 4. Sync & Close
- Performs automated Git commit and push
- Maps commit messages to JIRA ticket IDs
- Updates JIRA ticket status to "Done"
- Adds a comment to the ticket with commit SHA and test summary

---

## Backend Functioning

### 1. Project Management Integration
- Connects to JIRA via REST API using `jira` Python SDK
- Fetches epics and child user stories
- Updates story status based on pipeline progress
- Adds automated comments at key milestones

### 2. Story Validation Logic
- Gemini LLM evaluates story for:
  - Clear description
  - Defined acceptance criteria
  - Bounded scope
- Returns structured JSON: `{valid, reason, missing}`
- Pipeline halts and reports missing fields if invalid

### 3. Code Execution Logic
- Gemini reads existing project file structure
- Determines minimum required changes to fulfill the story
- Creates new files or modifies existing ones
- Handles edge cases: new modules, refactors, test additions

### 4. Automated Test Execution
- Runs `pytest` as a subprocess
- Parses output for pass/fail counts and error messages
- Feeds failure context back to code agent on retry
- Max 2 retries before pipeline marks story as failed

### 5. Version Control Integration
- Uses GitPython for all Git operations
- Stages only the files changed during execution
- Commit message format: `[EPIC-ID] Story Title`
- Pushes to feature branch, not directly to main

### 6. Workflow Automation
- On successful test + git push:
  - Transitions JIRA ticket to "Done" via workflow transition API
  - Adds detailed comment to ticket
- On failure:
  - Transitions to "In Review" or leaves in "In Progress"
  - Adds failure comment with error details

### 7. Schema Synchronization
- If story requires DB changes, Alembic generates and runs migration
- Migration files are committed alongside application code
- Ensures DB schema stays aligned with code at all times

---

## MCP Integrations

### JIRA MCP
| Function | Used In |
|----------|---------|
| Fetch Epic | `fetch_stories` node |
| Fetch Stories | `fetch_stories` node |
| Update Status | `update_jira` node |
| Add Comment | `update_jira` node |
| Transition Ticket | `update_jira` node |

### Git MCP
| Function | Used In |
|----------|---------|
| Read Repository | `execute_code` node |
| Stage Files | `sync_git` node |
| Create Commit | `sync_git` node |
| Push Branch | `sync_git` node |

### File System MCP
| Function | Used In |
|----------|---------|
| List Directory | `execute_code` node |
| Read File | `execute_code` node |
| Write File | `execute_code` node |
| Create Module | `execute_code` node |

### Database MCP
| Function | Used In |
|----------|---------|
| Run Migration | `execute_code` node |
| Check Schema | `execute_code` node |

---

## State Machine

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
  |
  v
RUNNING_TESTS
  |              \              \
  | (pass)        \ (fail,       \ (fail,
  v                \ retry<2)     \ retry>=2)
SYNCING_GIT        v              v
  |           EXECUTING_CODE    END (test_failed)
  v           (with context)
UPDATING_JIRA
  |
  v
END (success)
```

---

## Configuration Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `GEMINI_MODEL` | No | Model name (default: gemini-2.0-flash) |
| `JIRA_URL` | Yes | JIRA instance URL |
| `JIRA_USER` | Yes | JIRA user email |
| `JIRA_TOKEN` | Yes | JIRA API token |
| `GIT_REPO_PATH` | Yes | Path to target git repository |
| `GIT_BRANCH_PREFIX` | No | Branch prefix (default: feature/) |
| `DB_URL` | No | Database URL for schema sync |
| `MAX_CODE_RETRIES` | No | Max code gen retries (default: 2) |
| `LOG_LEVEL` | No | Logging level (default: INFO) |
