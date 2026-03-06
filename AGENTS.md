# AGENTS.md — LangGraph Nodes & Agent Responsibilities

## Overview

Each node in the LangGraph graph is an async function that receives `SDLCState`, performs its task (using tools and/or Gemini), and returns an updated `SDLCState`.

---

## Node 1: `fetch_stories`
**File:** `src/agents/jira_agent.py`

**Responsibility:**
- Connect to JIRA using credentials from settings
- Fetch the Epic by ID
- Retrieve all child User Stories
- Normalize stories into a standard dict format
- Populate `state["stories"]` and set `state["current_story"]` to the first pending story

**Tools Used:**
- `jira_tool.fetch_epic(epic_id)`
- `jira_tool.fetch_stories(epic_id)`

**Gemini Used:** No — pure API call, no reasoning needed

**State Updates:**
```python
state["stories"] = [...]
state["current_story"] = stories[0]
```

---

## Node 2: `validate_story`
**File:** `src/agents/validator_agent.py`

**Responsibility:**
- Use Gemini to evaluate whether the current story has:
  - A clear description
  - Defined acceptance criteria
  - Reasonable, well-scoped requirements
- Return a validation result with pass/fail and reasoning

**Tools Used:** None directly

**Gemini Used:** Yes — LLM evaluates story completeness via prompt

**Prompt Pattern:**
```
You are a senior BA. Evaluate this user story for completeness.
Story: {current_story}
Return JSON: {"valid": bool, "reason": str, "missing": list[str]}
```

**State Updates:**
```python
state["validation_result"] = {"valid": True/False, "reason": "...", "missing": [...]}
```

**Edge Condition:**
- `valid == True` → proceed to `execute_code`
- `valid == False` → route to END

---

## Node 3: `execute_code`
**File:** `src/agents/code_agent.py`

**Responsibility:**
- Use Gemini to interpret the story and determine required code changes
- Read existing project files via filesystem tools
- Apply changes (create new files or modify existing ones)
- Handle database schema changes if story requires it

**Tools Used:**
- `filesystem_tool.read_file(path)`
- `filesystem_tool.write_file(path, content)`
- `filesystem_tool.list_directory(path)`
- `db_tool.run_migration(description)`

**Gemini Used:** Yes — core reasoning for code generation and file modification

**Prompt Pattern:**
```
You are a senior Python developer.
Story: {current_story}
Existing files: {file_listing}
Relevant file contents: {file_contents}
Apply the minimum required changes to fulfill this story.
Return a list of file operations: [{"action": "write|modify", "path": "...", "content": "..."}]
```

**State Updates:**
```python
state["changed_files"] = ["src/...", "tests/..."]
```

**Retry Context:**
- On retry, `state["test_results"]` (failure details) is injected into prompt

---

## Node 4: `run_tests`
**File:** `src/agents/test_agent.py`

**Responsibility:**
- Execute `pytest` against the changed files (or full test suite)
- Parse stdout for pass/fail counts
- Return structured test results

**Tools Used:**
- `filesystem_tool.run_command("pytest tests/ -v --tb=short")`

**Gemini Used:** No — deterministic subprocess execution

**State Updates:**
```python
state["test_results"] = {
    "passed": 12,
    "failed": 0,
    "errors": [],
    "output": "..."
}
```

**Edge Condition:**
- `failed == 0` → proceed to `sync_git`
- `failed > 0` AND `retry_count < 2` → increment retry, go back to `execute_code`
- `failed > 0` AND `retry_count >= 2` → route to END with error

---

## Node 5: `sync_git`
**File:** `src/agents/git_agent.py`

**Responsibility:**
- Stage all changed files
- Create a commit with a message tied to the JIRA ticket
- Push to the remote branch
- Store the commit SHA in state

**Tools Used:**
- `git_tool.stage_files(file_list)`
- `git_tool.create_commit(message)`
- `git_tool.push_branch(branch)`

**Gemini Used:** No — deterministic Git operations

**Commit Message Format:**
```
[{epic_id}] {story_title}

Story: {story_id}
Auto-committed by Automated SDLC pipeline
```

**State Updates:**
```python
state["commit_sha"] = "abc123..."
```

---

## Node 6: `update_jira`
**File:** `src/agents/jira_agent.py`

**Responsibility:**
- Transition the JIRA ticket to "Done"
- Add a comment linking the commit SHA and test results

**Tools Used:**
- `jira_tool.update_status(story_id, "Done")`
- `jira_tool.add_comment(story_id, comment_body)`

**Gemini Used:** No — pure API call

**Comment Format:**
```
Automated SDLC pipeline completed.
Commit: {commit_sha}
Tests: {passed} passed, {failed} failed
Branch: {branch_name}
```

**State Updates:**
```python
state["jira_status"] = "Done"
```

---

## Graph Edge Summary

```python
graph.add_edge("fetch_stories", "validate_story")
graph.add_conditional_edges("validate_story", route_validation, {
    "valid": "execute_code",
    "invalid": END
})
graph.add_edge("execute_code", "run_tests")
graph.add_conditional_edges("run_tests", route_tests, {
    "pass": "sync_git",
    "retry": "execute_code",
    "fail": END
})
graph.add_edge("sync_git", "update_jira")
graph.add_edge("update_jira", END)
```
