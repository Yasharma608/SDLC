# AGENTS.md — Pipeline Nodes & Agent Responsibilities

## Overview

The system has two independent entry points:

**1. AI Backlog Planner** (`sdlc plan`) — upstream, standalone
```
problem statement → [generate_backlog] → [create_backlog_in_jira] → JIRA epics + stories created
```

**2. SDLC Pipeline** (`sdlc run`) — downstream, operates on existing JIRA stories
```
fetch_stories → validate_story → execute_code → run_tests → sync_git → update_jira
                      ↓                ↓
                   (invalid)      (fail, retry)
                      ↓                ↓
                     END          execute_code
```

Each pipeline node is an async function that receives `SDLCState`, performs its task, and returns an updated `SDLCState`. Three functions use Claude; the rest are pure Python.

---

---

## Planner Agent: `generate_backlog` + `create_backlog_in_jira`
**File:** `src/agents/planner_agent.py`
**Claude Used:** Yes — **Claude API** (`anthropic.AsyncAnthropic`)
**CLI Command:** `sdlc plan --problem "..." --project PROJ [--dry-run]`

**Responsibility:**
- Accept a plain-English problem description
- Call Claude to decompose it into 3–7 Epics, each with 2–5 User Stories
- Optionally create all Epics and Stories in JIRA via existing `jira_tool` functions

**How Claude is used:**
```
anthropic.AsyncAnthropic
  model: claude-sonnet-4-6
  max_tokens: 8192
  system: "Expert Agile Product Owner — return ONLY valid JSON"
  input: problem statement + structured format instructions
  output: { project_title, summary, epics: [{ title, description, stories: [...] }] }
```

**Story format enforced:** `"As a <user>, I want to <action> so that <benefit>"`

**Tools Called:**
- `jira_tool.create_epic(title, description, project_key)` — once per epic
- `jira_tool.create_story(title, description, criteria, epic_key, project_key)` — once per story

**Returns:**
```python
{
    "epics_created": 3,
    "stories_created": 11,
    "epics": [{"key": "PROJ-1", "title": "...", "url": "...", "stories": [...]}]
}
```

**Dry-run behaviour:** Claude API is always called (to generate the backlog); JIRA creation is skipped. Rich table previews epic titles and story counts.

---

## Node 1: `fetch_stories`
**File:** `src/agents/jira_agent.py`
**Claude Used:** No — pure JIRA SDK calls

**Responsibility:**
- Connect to JIRA using credentials from settings
- Fetch the Epic by ID
- Retrieve all child User Stories
- Filter out stories already in "Done" status
- Normalize stories into `StoryDict` format
- Set `current_story` to the first pending story

**Tools Called:**
- `jira_tool.fetch_epic(epic_id)`
- `jira_tool.fetch_stories(epic_id)`

**State Updates:**
```python
state["stories"] = [StoryDict(...), ...]
state["current_story"] = stories[0]
```

**Exit Conditions:**
- No pending stories → `state["error"] = "No pending stories"` → pipeline stops

---

## Node 2: `validate_story`
**File:** `src/agents/validator_agent.py`
**Claude Used:** Yes — **Claude API** (`anthropic.AsyncAnthropic`)

**Responsibility:**
- Use Claude to evaluate whether the current story is ready for development
- Check for: clear description, defined acceptance criteria, bounded scope
- Return a structured validation result

**How Claude is used:**
```
anthropic.AsyncAnthropic
  model: claude-sonnet-4-6
  input: story title + description + acceptance criteria
  output: {"valid": bool, "reason": str, "missing": list[str]}
```

**State Updates:**
```python
state["validation_result"] = {
    "valid": True | False,
    "reason": "one sentence explanation",
    "missing": ["acceptance criteria", ...]
}
```

**Exit Conditions:**
- `valid == False` → pipeline stops, logs reason

---

## Node 3: `execute_code`
**File:** `src/agents/code_agent.py`
**Claude Used:** Yes — **Claude Code SDK** (`claude_code_sdk.query`)

**Responsibility:**
- Spawn a Claude Code sub-agent inside the target repository (`GIT_REPO_PATH`)
- The agent autonomously implements the User Story using built-in tools
- Detect which files were changed after the agent finishes (via `git status`)

**How Claude Code is used:**
```
claude_code_sdk.query(
  prompt = story title + description + acceptance criteria + retry context,
  options = ClaudeCodeOptions(
    cwd = GIT_REPO_PATH,
    allowed_tools = ["Read", "Write", "Edit", "Bash", "Glob", "Grep"],
    max_turns = 30,
  )
)
```

**What the Claude Code agent does (autonomously):**
1. Lists the directory to understand project structure
2. Reads relevant existing files
3. Writes or edits files to implement the story
4. Runs `python -m pytest` to self-verify
5. Iterates until satisfied or max_turns reached

**Retry Context:**
- On retry, the previous test failure output is injected into the prompt so Claude can self-correct

**State Updates:**
```python
state["changed_files"] = ["src/feature.py", "tests/test_feature.py", ...]
```

**Exit Conditions:**
- Claude Code sub-agent returns error → `state["error"]` set → pipeline stops

---

## Node 4: `run_tests`
**File:** `src/agents/test_agent.py`
**Claude Used:** No — deterministic subprocess execution

**Responsibility:**
- Run the full pytest test suite against the target repo
- Parse stdout for pass/fail counts and FAILED lines
- Increment retry counter on failure

**Tools Called:**
- `filesystem_tool.run_command("python -m pytest tests/ -v --tb=short -q")`

**State Updates:**
```python
state["test_results"] = {
    "passed": 12,
    "failed": 0,
    "errors": ["FAILED tests/test_x.py::test_foo"],
    "output": "..."
}
state["retry_count"] += 1  # only on failure
```

**Exit Conditions:**
- `failed == 0` → proceed to `sync_git`
- `failed > 0` AND `retry_count < max_code_retries` → back to `execute_code`
- `failed > 0` AND `retry_count >= max_code_retries` → pipeline stops

---

## Node 5: `sync_git`
**File:** `src/agents/git_agent.py`
**Claude Used:** No — deterministic Git operations via GitPython

**Responsibility:**
- Create a feature branch named `feature/{story-id}-{story-slug}`
- Stage all files in `state["changed_files"]`
- Create a commit linking back to the JIRA ticket
- Push the branch to remote origin

**Tools Called:**
- `git_tool.get_current_branch()`
- `git_tool.create_branch(branch_name)`
- `git_tool.stage_files(file_paths)`
- `git_tool.create_commit(message)`
- `git_tool.push_branch(branch_name)`

**Commit Message Format:**
```
[STORY-ID] story title

Story: STORY-ID
Auto-committed by Automated SDLC pipeline
```

**State Updates:**
```python
state["commit_sha"] = "abc123def456..."
state["branch_name"] = "feature/story-42-add-user-auth"
```

---

## Node 6: `update_jira`
**File:** `src/agents/jira_agent.py`
**Claude Used:** No — pure JIRA SDK calls

**Responsibility:**
- Transition the JIRA ticket to "Done"
- Post a summary comment linking commit SHA, branch, and test results

**Tools Called:**
- `jira_tool.update_status(story_id, "Done")`
- `jira_tool.add_comment(story_id, comment_body)`

**Comment Format:**
```
Automated SDLC pipeline completed.

- Commit: `abc123`
- Branch: `feature/story-42-add-user-auth`
- Tests: 12 passed, 0 failed
```

**State Updates:**
```python
state["jira_status"] = "Done"
```

---

## Pipeline Routing Summary

```python
# src/pipeline.py

state = await fetch_stories_node(state)
if state["error"] or not state["current_story"]:
    return state                          # → END

state = await validate_story_node(state)
if not state["validation_result"]["valid"]:
    return state                          # → END

while True:
    state = await execute_code_node(state)
    if state["error"]:
        return state                      # → END

    state = await run_tests_node(state)
    if test_results["failed"] == 0:
        break                             # → sync_git
    if retry_count >= max_retries:
        return state                      # → END
    # else: loop back to execute_code

state = await sync_git_node(state)
state = await update_jira_node(state)
return state                              # → END (success)
```
