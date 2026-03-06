# Claude Code Execution Guide — Automated SDLC Module

How this project was built using Claude Code, step by step.
A practical reference for building complex agentic Python projects with Claude Code.

---

## What We Built

An end-to-end Automated SDLC pipeline that connects:

```
JIRA (requirements) → Async Pipeline (orchestration)
    → Claude API (validation) → Claude Code SDK (code execution)
    → File System (code changes) → pytest (verification)
    → Git (version control) → JIRA (close ticket)
```

**Stack:** Python 3.12, anthropic SDK, claude-code-sdk, JIRA SDK, GitPython, SQLAlchemy/Alembic, Typer, Loguru, pytest

---

## How Claude Code Was Used

Claude Code acted as the **coding agent** throughout — reading files, writing code, running commands, and verifying output at every step. The human directed *what* to build; Claude Code handled *how*.

### Key Claude Code Behaviours Observed
- Reads existing files before modifying them (never overwrites blindly)
- Runs verification commands after every phase (import checks, test runs)
- Fixes errors immediately rather than moving on
- Keeps memory across sessions via `.claude/memory/` files
- Follows project conventions once they are established in `CLAUDE.md`

---

## Phase 0 — Before Writing Any Code

### Problem
Starting a complex project without structure leads to inconsistency across sessions. Claude Code has no memory of previous sessions by default.

### Solution: Scaffold First

Before writing a single line of Python, we created the documentation and memory layer.

**Files created:**

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Auto-loaded by Claude Code every session. Contains project purpose, stack, conventions, file structure, and run commands. The single most important file. |
| `ARCHITECTURE.md` | System design, data flow diagram, state schema, MCP integration map. |
| `AGENTS.md` | Every pipeline node documented — tools used, Claude prompts, state inputs/outputs, routing logic. |
| `TASKS.md` | Build progress tracker across 8 phases. Updated after each phase. |
| `docs/module4.md` | Full product specification for Module 4. |
| `.env.example` | Template for all required environment variables. |
| `.claude/memory/MEMORY.md` | Cross-session memory — build status, key file paths, conventions. |
| `.claude/memory/patterns.md` | Confirmed coding patterns (node signature, tool pattern, router pattern). |

### Best Practice
> Always scaffold documentation before code. `CLAUDE.md` is your contract with Claude Code. Every session starts by reading it. If it is not there, every session starts blind.

---

## Phase 1 — Project Foundation

### What Was Built
- `pyproject.toml` — all dependencies declared upfront (anthropic, claude-code-sdk, JIRA, GitPython, SQLAlchemy, Typer, Loguru, pytest)
- `config/__init__.py`, `src/__init__.py`, `src/state/__init__.py`, `src/agents/__init__.py`, `src/tools/__init__.py` — package structure

### Key Decision
Used `hatchling` as build backend. Required explicit configuration:
```toml
[tool.hatch.build.targets.wheel]
packages = ["src", "config"]
```
Without this, `pip install -e .` fails silently with a metadata error.

### Best Practice
> Declare all dependencies in `pyproject.toml` before building. Install them early (`pip install -e ".[dev]"`) so import errors surface at the start, not mid-build.

---

## Phase 2 — State Schema & Settings

### What Was Built

**`config/settings.py`** — Pydantic `BaseSettings` with lazy loading:
```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

class _SettingsProxy:
    def __getattr__(self, name):
        return getattr(get_settings(), name)

settings = _SettingsProxy()
```

**Why lazy?** Without this, `import config.settings` fails if `.env` is missing — which breaks `--help`, test imports, and CI environments that don't have secrets.

**`src/state/sdlc_state.py`** — Pipeline shared state:
```python
class SDLCState(TypedDict):
    epic_id: str
    stories: list[StoryDict]
    current_story: StoryDict | None
    validation_result: ValidationResult | None
    changed_files: list[str]
    retry_count: int
    test_results: TestResults | None
    commit_sha: str
    branch_name: str
    jira_status: str
    error: str
    metadata: dict[str, Any]
```

With a factory function:
```python
def initial_state(epic_id: str) -> SDLCState:
    return SDLCState(epic_id=epic_id, stories=[], ...)
```

### Best Practice
> Define your state schema before writing any agents. Every node reads from and writes to this schema — it is the contract between all parts of the pipeline. Using `TypedDict` gives type safety without runtime overhead.

---

## Phase 3 — Tools (MCP Wrappers)

### What Was Built
16 plain Python functions across 4 files (no framework decorators):

| File | Functions | External System |
|------|-----------|----------------|
| `src/tools/jira_tool.py` | `fetch_epic`, `fetch_stories`, `update_status`, `add_comment` | JIRA REST API |
| `src/tools/git_tool.py` | `list_repo_files`, `get_current_branch`, `create_branch`, `stage_files`, `create_commit`, `push_branch` | GitPython |
| `src/tools/filesystem_tool.py` | `read_file`, `write_file`, `list_directory`, `file_exists`, `run_command` | OS filesystem |
| `src/tools/db_tool.py` | `get_schema_info`, `run_migration`, `execute_sql` | SQLAlchemy + Alembic |

### Tool Pattern
```python
def fetch_epic(epic_id: str) -> dict:
    """Fetch a JIRA Epic by ID and return its summary and description."""
    try:
        client = _client()
        issue = client.issue(epic_id)
        return {"id": issue.key, "title": issue.fields.summary, ...}
    except Exception as e:
        logger.error(f"fetch_epic failed for {epic_id}: {e}")
        raise
```

### Design Rules for Tools
1. **One responsibility per tool** — tools do one thing. Agents compose tools.
2. **Always raise on failure** — do not swallow exceptions. Let the agent node handle errors.
3. **Use `loguru` for all logging** — `logger.info`, `logger.error`. Never `print`.
4. **Accept and return plain Python types** — `str`, `dict`, `list`. No custom objects.
5. **All paths relative to `settings.git_repo_path`** — never hardcode absolute paths.

### Verification Pattern
After building tools, Claude Code verified them with a dummy env:
```bash
python -c "
import os
os.environ.update({'ANTHROPIC_API_KEY': 'test', ...})
from src.tools.jira_tool import fetch_epic, ...
print('All tools imported OK')
"
```

### Best Practice
> Tools are the safest layer to test in isolation. Build them first, mock them in every agent test. A tool that raises on failure is better than one that returns empty results silently.

---

## Phase 4 — Agents (Pipeline Nodes)

### What Was Built
6 async node functions across 5 files:

| Node | File | LLM Used | Responsibility |
|------|------|----------|----------------|
| `fetch_stories_node` | `jira_agent.py` | No | Fetch Epic + Stories from JIRA |
| `validate_story_node` | `validator_agent.py` | Claude API | Evaluates story completeness |
| `execute_code_node` | `code_agent.py` | Claude Code SDK | Sub-agent reads files and implements story |
| `run_tests_node` | `test_agent.py` | No | Run pytest, parse results |
| `sync_git_node` | `git_agent.py` | No | Stage, commit, push |
| `update_jira_node` | `jira_agent.py` | No | Close ticket, add comment |

### Node Pattern (all nodes follow this exactly)
```python
async def node_name(state: SDLCState) -> SDLCState:
    try:
        # do work using tools
        return {**state, "field": updated_value, "error": ""}
    except Exception as e:
        logger.error(f"[node_name] Failed: {e}")
        return {**state, "error": str(e)}
```

**Rules:**
- Always `async def`
- Always `{**state, ...}` — spread existing state, override only what changed
- Always set `"error": ""` on success, `"error": str(e)` on failure
- Never mutate state in place

### Claude API Pattern (validator_agent)
```python
import anthropic

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
response = await client.messages.create(
    model=settings.claude_model,
    max_tokens=512,
    system="You are a senior BA...",
    messages=[{"role": "user", "content": prompt}],
)
raw = response.content[0].text.strip()
```

### Claude Code SDK Pattern (code_agent)
```python
from claude_code_sdk import query, ClaudeCodeOptions

async for message in query(
    prompt=story_prompt,
    options=ClaudeCodeOptions(
        cwd=settings.git_repo_path,
        allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep"],
        max_turns=30,
    )
):
    # handle AssistantMessage / ResultMessage events
```

### Prompt Engineering Pattern
All LLM prompts:
1. Define the role: `"You are a senior Python developer..."`
2. Provide structured input: story title, description, criteria
3. For Claude API (validation): `"Respond with ONLY valid JSON in this format: {...}"`
4. Strip markdown fences if present (Claude rarely wraps, but handled defensively)

```python
raw = response.content.strip()
if raw.startswith("```"):
    raw = raw.split("```")[1]
    if raw.startswith("json"):
        raw = raw[4:]
    raw = raw.strip()
parsed = json.loads(raw)
```

### Retry Context Injection
When `execute_code_node` retries after test failure, the failure context is injected into the prompt:
```python
def _build_retry_context(state):
    if state["retry_count"] == 0:
        return ""
    return (
        f"PREVIOUS ATTEMPT FAILED (retry {state['retry_count']}).\n"
        f"Test errors:\n{errors}\n"
        "Fix the issues above.\n"
    )
```

### Best Practice
> Claude is used only where reasoning is needed (2 of 6 nodes). Mechanical API calls do not need an LLM. Using LLMs for everything increases latency and cost; using them only where reasoning adds value keeps the pipeline fast and reliable.

---

## Phase 5 — Graph Assembly

### What Was Built
`src/pipeline.py` — sequences all 6 nodes with conditional routing and retry logic.

### Pipeline Pattern
```python
async def run_pipeline(state: SDLCState) -> SDLCState:
    state = await fetch_stories_node(state)
    if state["error"] or not state["current_story"]:
        return state  # → END

    state = await validate_story_node(state)
    if not state["validation_result"]["valid"]:
        return state  # → END

    while True:
        state = await execute_code_node(state)
        if state["error"]:
            return state

        state = await run_tests_node(state)
        if state["test_results"]["failed"] == 0:
            break
        if state["retry_count"] >= settings.max_code_retries:
            return state  # → END (retries exhausted)

    state = await sync_git_node(state)
    state = await update_jira_node(state)
    return state
```

### Final Pipeline Shape
```
fetch_stories
    ├─ (error/no stories) → END
    └─ validate_story
          ├─ (invalid) → END
          └─ execute_code ←─────────────┐
                └─ run_tests            │ retry
                      ├─ (pass) → sync_git → update_jira → END
                      ├─ (retry available) ──────────────────┘
                      └─ (retries exhausted) → END
```

### Best Practice
> Define routing logic explicitly in the pipeline function. Inline `if` checks on state are easier to read and test than a graph framework's edge declarations. Clear code beats clever abstractions.

---

## Phase 6 — CLI Entry Point

### What Was Built
`main.py` — Typer CLI with two commands:

```bash
sdlc run --epic EPIC-123           # full pipeline
sdlc validate --epic EPIC-123      # validation only (no code changes)
```

### CLI Pattern
```python
import typer
from rich.console import Console

app = typer.Typer()
console = Console()

@app.command()
def run(
    epic: str = typer.Option(..., "--epic", "-e"),
    log_level: str = typer.Option("INFO", "--log-level"),
):
    state = initial_state(epic_id=epic)
    final_state = asyncio.run(run_pipeline(state))
    _print_summary(final_state)
```

### Logging Setup
```python
from loguru import logger

logger.remove()
logger.add(sys.stderr, level="INFO", colorize=True)     # console
logger.add("sdlc.log", level="DEBUG", rotation="10 MB") # file
```

### Best Practice
> The CLI should do three things only: configure logging, invoke the pipeline, print results. All business logic belongs in agents and tools. A clean CLI makes the pipeline easy to test and easy to call from other systems.

---

## Phase 7 & 8 — Tests

### What Was Built
40 tests across 5 files — all passing:

| File | Tests | Strategy |
|------|-------|----------|
| `tests/conftest.py` | Fixtures | Shared `sample_story`, `incomplete_story`, `base_state` fixtures; dummy env vars |
| `tests/test_validator.py` | 6 | Mock `anthropic.AsyncAnthropic`; test valid/invalid/no-story/bad-JSON/markdown-fences/exception |
| `tests/test_jira_tool.py` | 7 | Mock JIRA client; test all 4 tool functions including edge cases |
| `tests/test_git_tool.py` | 7 | Mock GitPython repo; test all 6 tool functions |
| `tests/test_code_agent.py` | 5 | Mock `claude_code_sdk.query` + `_detect_changed_files`; test success, error, retry context |
| `tests/test_graph.py` | 10 | Integration-test full pipeline with all nodes mocked at `src.pipeline.*` |

### Mocking Pattern for Claude API (validator)
```python
@pytest.mark.asyncio
async def test_valid_story_passes(base_state):
    block = MagicMock()
    block.text = json.dumps({"valid": True, "reason": "ok", "missing": []})
    mock_response = MagicMock()
    mock_response.content = [block]

    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    with patch("anthropic.AsyncAnthropic", return_value=mock_client):
        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is True
```

### Mocking Pattern for Claude Code SDK (code agent)
```python
async def mock_query(*args, **kwargs):
    yield result_message  # AsyncMock of ResultMessage

with patch("src.agents.code_agent.query", side_effect=mock_query), \
     patch("src.agents.code_agent._detect_changed_files", return_value=["src/x.py"]):
    result = await execute_code_node(state)
```

### Integration Test Pattern (full pipeline)
```python
@pytest.mark.asyncio
async def test_full_pipeline_happy_path():
    async def mock_fetch(state):
        return {**state, "stories": [story], "current_story": story, "error": ""}
    # ... mock all 6 nodes

    with patch("src.pipeline.fetch_stories_node", mock_fetch), \
         patch("src.pipeline.validate_story_node", mock_validate), \
         # ...
        result = await run_pipeline(initial_state("EPIC-10"))

    assert result["jira_status"] == "Done"
```

### conftest.py Pattern
```python
# Set env vars BEFORE any imports that trigger settings load
import os
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("JIRA_URL", "https://test.atlassian.net")
# ...
```

### Best Practice
> Test nodes by mocking the LLM client (Claude API or Claude Code SDK). Test the pipeline by mocking the nodes themselves. Tools are plain functions — test them by mocking their external clients (_client, _repo, etc.). This three-layer approach gives complete coverage without hitting any external API.

---

## Environment Issue Encountered & Fixed

### Problem
System Python was 3.9. Project requires 3.11+. `str | None` syntax fails on 3.9.

### Fix
Used existing conda environment `agentenv` (Python 3.12):
```bash
conda run -n agentenv python -m pytest tests/ -v
conda run -n agentenv pip install -e ".[dev]"
```

### Best Practice
> Always verify the Python version at the start of a session. Add the correct Python command to `CLAUDE.md` so every future session uses the right interpreter.

---

## Settings Lazy Loading Issue Encountered & Fixed

### Problem
`settings = Settings()` at module level caused every import to fail if `.env` was missing — breaking `--help`, tests, and CI.

### Fix
```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

class _SettingsProxy:
    def __getattr__(self, name):
        return getattr(get_settings(), name)

settings = _SettingsProxy()
```

Settings are now only loaded when first accessed, not at import time.

### Best Practice
> Never instantiate settings at module level. Always use a lazy loader. This makes your modules importable in any environment, even without credentials.

---

## File Structure — Final

```
automated-sdlc/
├── CLAUDE.md               ← Claude Code reads this every session
├── ARCHITECTURE.md         ← System design reference
├── AGENTS.md               ← Node-by-node specification
├── TASKS.md                ← Build progress tracker
├── claudeexecution.md      ← This file
├── README.md               ← User-facing documentation
├── pyproject.toml          ← Dependencies + build config
├── .env.example            ← Environment variable template
├── main.py                 ← CLI entry point (Typer)
├── docs/
│   └── module4.md          ← Full product specification
├── config/
│   ├── __init__.py
│   └── settings.py         ← Pydantic settings (lazy-loaded)
├── src/
│   ├── __init__.py
│   ├── pipeline.py         ← Async pipeline runner (main orchestrator)
│   ├── graph.py            ← Backward-compat shim wrapping pipeline.py
│   ├── state/
│   │   ├── __init__.py
│   │   └── sdlc_state.py   ← SDLCState TypedDict + initial_state()
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── jira_tool.py    ← 4 plain Python functions
│   │   ├── git_tool.py     ← 6 plain Python functions
│   │   ├── filesystem_tool.py ← 5 plain Python functions
│   │   └── db_tool.py      ← 3 plain Python functions
│   └── agents/
│       ├── __init__.py
│       ├── jira_agent.py   ← fetch_stories_node, update_jira_node
│       ├── validator_agent.py ← validate_story_node (Claude API)
│       ├── code_agent.py   ← execute_code_node (Claude Code SDK)
│       ├── test_agent.py   ← run_tests_node
│       └── git_agent.py    ← sync_git_node
└── tests/
    ├── __init__.py
    ├── conftest.py         ← Shared fixtures + env setup
    ├── test_validator.py   ← 6 tests
    ├── test_jira_tool.py   ← 7 tests
    ├── test_git_tool.py    ← 7 tests
    ├── test_code_agent.py  ← 5 tests
    └── test_graph.py       ← 15 tests (routers + integration)
```

---

## Build Order — Why This Sequence Matters

```
Docs & Memory → State Schema → Tools → Agents → Graph → CLI → Tests
```

| Step | Why this order |
|------|---------------|
| Docs first | Claude Code reads CLAUDE.md every session. Without it, conventions drift. |
| State schema second | Every agent depends on SDLCState. Define the contract before the implementors. |
| Tools before agents | Agents import tools. Tools are independently testable and have no dependencies on agents. |
| Agents before graph | Graph imports agents. Agents must exist before they can be wired together. |
| Graph before CLI | CLI imports and invokes the graph. |
| Tests last | Tests mock all layers — easiest to write once the real code is stable. |

---

## Claude Code Best Practices — Summary

| Practice | Why |
|---------|-----|
| Create `CLAUDE.md` before any code | Sets conventions for every future session |
| Scaffold docs before code | Architecture clarity prevents rework |
| Verify each phase with an import check or test run | Catches errors immediately, not 3 phases later |
| Use `{**state, "field": value}` in every node | Immutable state updates prevent subtle bugs |
| Keep tools thin — one job each | Tools are independently testable; agents compose them |
| Lazy-load settings | Modules import cleanly without credentials |
| Mock at the right layer in tests | Mock `_llm()` for node tests, mock nodes for graph tests |
| Update `TASKS.md` after every phase | Tracks progress across sessions |
| Save patterns to `.claude/memory/patterns.md` | Prevents inconsistency across sessions |
| Use `loguru` not `print` | Structured, levelled, rotatable logs from day one |
