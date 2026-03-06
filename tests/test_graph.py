"""
Integration tests for the full SDLC pipeline (src/pipeline.py).
All external calls (JIRA, Git, Claude API, Claude Code SDK, filesystem) are mocked.
These tests verify routing logic and state flow end-to-end.
"""
import pytest
from unittest.mock import patch

from src.pipeline import run_pipeline
from src.graph import compile_graph
from src.state.sdlc_state import initial_state


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _story():
    return {
        "id": "PROJ-42",
        "title": "Add login endpoint",
        "description": "Create POST /auth/login",
        "criteria": "Returns 200 with JWT on valid credentials",
        "status": "In Progress",
        "epic_id": "EPIC-10",
    }


def _patch_all_nodes(
    fetch_result=None,
    validation_result=None,
    code_result=None,
    test_result=None,
    git_result=None,
    jira_result=None,
):
    story = _story()

    async def mock_fetch(state):
        return {**state, **(fetch_result or {
            "stories": [story], "current_story": story, "error": "",
        })}

    async def mock_validate(state):
        return {**state, **(validation_result or {
            "validation_result": {"valid": True, "reason": "ok", "missing": []}, "error": "",
        })}

    async def mock_execute(state):
        return {**state, **(code_result or {
            "changed_files": ["src/auth/login.py"], "error": "",
        })}

    async def mock_tests(state):
        return {**state, **(test_result or {
            "test_results": {"passed": 3, "failed": 0, "errors": [], "output": "3 passed"},
            "error": "",
        })}

    async def mock_git(state):
        return {**state, **(git_result or {
            "commit_sha": "abc123", "branch_name": "feature/proj-42-add-login", "error": "",
        })}

    async def mock_jira(state):
        return {**state, **(jira_result or {
            "jira_status": "Done", "error": "",
        })}

    return (
        patch("src.pipeline.fetch_stories_node", mock_fetch),
        patch("src.pipeline.validate_story_node", mock_validate),
        patch("src.pipeline.execute_code_node", mock_execute),
        patch("src.pipeline.run_tests_node", mock_tests),
        patch("src.pipeline.sync_git_node", mock_git),
        patch("src.pipeline.update_jira_node", mock_jira),
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_pipeline_happy_path():
    patches = _patch_all_nodes()
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        state = initial_state("EPIC-10")
        result = await run_pipeline(state)

    assert result["error"] == ""
    assert len(result["story_results"]) == 1
    sr = result["story_results"][0]
    assert sr["outcome"] == "done"
    assert sr["commit_sha"] == "abc123"
    assert sr["id"] == "PROJ-42"


@pytest.mark.asyncio
async def test_compile_graph_adapter_works():
    """compile_graph() shim must still work for backward compat."""
    patches = _patch_all_nodes()
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    assert result["story_results"][0]["outcome"] == "done"


# ---------------------------------------------------------------------------
# Routing — fetch failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_stops_on_fetch_error():
    patches = _patch_all_nodes(
        fetch_result={"stories": [], "current_story": None, "error": "JIRA down"}
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        result = await run_pipeline(initial_state("EPIC-10"))

    assert result["story_results"] == []
    assert result["error"] == "JIRA down"


@pytest.mark.asyncio
async def test_pipeline_stops_when_no_stories():
    patches = _patch_all_nodes(
        fetch_result={"stories": [], "current_story": None, "error": "No pending stories"}
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        result = await run_pipeline(initial_state("EPIC-10"))

    assert result["story_results"] == []


# ---------------------------------------------------------------------------
# Routing — validation failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_stops_on_validation_failure():
    patches = _patch_all_nodes(
        validation_result={
            "validation_result": {"valid": False, "reason": "missing criteria", "missing": ["criteria"]},
            "error": "",
        }
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        result = await run_pipeline(initial_state("EPIC-10"))

    assert len(result["story_results"]) == 1
    sr = result["story_results"][0]
    assert sr["outcome"] == "skipped"
    assert "missing criteria" in sr["reason"]


# ---------------------------------------------------------------------------
# Routing — test retry
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_retries_on_test_failure_then_succeeds():
    call_count = {"execute": 0, "tests": 0}

    async def mock_fetch(state):
        story = _story()
        return {**state, "stories": [story], "current_story": story, "error": ""}

    async def mock_validate(state):
        return {**state, "validation_result": {"valid": True, "reason": "ok", "missing": []}, "error": ""}

    async def mock_execute(state):
        call_count["execute"] += 1
        return {**state, "changed_files": ["src/auth/login.py"], "error": ""}

    async def mock_tests(state):
        call_count["tests"] += 1
        if call_count["tests"] == 1:
            return {**state,
                    "test_results": {"passed": 0, "failed": 1, "errors": ["AssertionError"], "output": ""},
                    "retry_count": 1, "error": ""}
        return {**state,
                "test_results": {"passed": 2, "failed": 0, "errors": [], "output": "2 passed"},
                "error": ""}

    async def mock_git(state):
        return {**state, "commit_sha": "def456", "branch_name": "feature/proj-42", "error": ""}

    async def mock_jira(state):
        return {**state, "jira_status": "Done", "error": ""}

    with patch("src.pipeline.fetch_stories_node", mock_fetch), \
         patch("src.pipeline.validate_story_node", mock_validate), \
         patch("src.pipeline.execute_code_node", mock_execute), \
         patch("src.pipeline.run_tests_node", mock_tests), \
         patch("src.pipeline.sync_git_node", mock_git), \
         patch("src.pipeline.update_jira_node", mock_jira):

        result = await run_pipeline(initial_state("EPIC-10"))

    assert call_count["execute"] == 2
    assert call_count["tests"] == 2
    assert result["story_results"][0]["outcome"] == "done"


@pytest.mark.asyncio
async def test_pipeline_ends_after_max_retries():
    async def mock_fetch(state):
        story = _story()
        return {**state, "stories": [story], "current_story": story, "error": ""}

    async def mock_validate(state):
        return {**state, "validation_result": {"valid": True, "reason": "ok", "missing": []}, "error": ""}

    async def mock_execute(state):
        return {**state, "changed_files": ["src/auth/login.py"], "error": ""}

    async def mock_tests(state):
        # Always fail, always at/above max retries
        return {**state,
                "test_results": {"passed": 0, "failed": 1, "errors": ["fail"], "output": ""},
                "retry_count": 2, "error": ""}

    async def mock_git(state):
        return {**state, "commit_sha": "", "branch_name": "", "error": ""}

    async def mock_jira(state):
        return {**state, "jira_status": "Done", "error": ""}

    with patch("src.pipeline.fetch_stories_node", mock_fetch), \
         patch("src.pipeline.validate_story_node", mock_validate), \
         patch("src.pipeline.execute_code_node", mock_execute), \
         patch("src.pipeline.run_tests_node", mock_tests), \
         patch("src.pipeline.sync_git_node", mock_git), \
         patch("src.pipeline.update_jira_node", mock_jira):

        result = await run_pipeline(initial_state("EPIC-10"))

    # Story errored — git and jira never ran
    assert result["story_results"][0]["outcome"] == "error"


# ---------------------------------------------------------------------------
# Routing — git failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_stops_on_git_failure():
    patches = _patch_all_nodes(
        git_result={"commit_sha": "", "branch_name": "", "error": "remote rejected"}
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        result = await run_pipeline(initial_state("EPIC-10"))

    assert result["story_results"][0]["outcome"] == "error"
    assert result["story_results"][0]["error"] == "remote rejected"


# ---------------------------------------------------------------------------
# Dry-run mode
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_dry_run_stops_after_validation():
    patches = _patch_all_nodes()
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        result = await run_pipeline(initial_state("EPIC-10"), dry_run=True)

    assert result["story_results"][0]["outcome"] == "dry-run"
    # Ensure no commit was made
    assert result["story_results"][0].get("commit_sha") is None


# ---------------------------------------------------------------------------
# Multi-story loop
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_processes_multiple_stories():
    story1 = {**_story(), "id": "PROJ-42", "title": "Add login"}
    story2 = {**_story(), "id": "PROJ-43", "title": "Add logout"}

    async def mock_fetch(state):
        return {**state, "stories": [story1, story2], "current_story": story1, "error": ""}

    async def mock_validate(state):
        return {**state, "validation_result": {"valid": True, "reason": "ok", "missing": []}, "error": ""}

    commit_counter = {"n": 0}

    async def mock_execute(state):
        return {**state, "changed_files": ["src/f.py"], "error": ""}

    async def mock_tests(state):
        return {**state, "test_results": {"passed": 1, "failed": 0, "errors": [], "output": ""}, "error": ""}

    async def mock_git(state):
        commit_counter["n"] += 1
        sha = f"sha{commit_counter['n']}"
        return {**state, "commit_sha": sha, "branch_name": "feature/x", "error": ""}

    async def mock_jira(state):
        return {**state, "jira_status": "Done", "error": ""}

    with patch("src.pipeline.fetch_stories_node", mock_fetch), \
         patch("src.pipeline.validate_story_node", mock_validate), \
         patch("src.pipeline.execute_code_node", mock_execute), \
         patch("src.pipeline.run_tests_node", mock_tests), \
         patch("src.pipeline.sync_git_node", mock_git), \
         patch("src.pipeline.update_jira_node", mock_jira):

        result = await run_pipeline(initial_state("EPIC-10"))

    assert len(result["story_results"]) == 2
    assert result["story_results"][0]["outcome"] == "done"
    assert result["story_results"][0]["id"] == "PROJ-42"
    assert result["story_results"][1]["outcome"] == "done"
    assert result["story_results"][1]["id"] == "PROJ-43"
