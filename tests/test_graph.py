"""
Integration tests for the full LangGraph pipeline.
All external calls (JIRA, Git, Gemini, filesystem) are mocked.
These tests verify routing logic and state flow end-to-end.
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.graph import compile_graph, route_after_fetch, route_after_validation, route_after_tests
from src.state.sdlc_state import initial_state, SDLCState


# ---------------------------------------------------------------------------
# Unit tests for conditional routers
# ---------------------------------------------------------------------------

def test_route_after_fetch_proceeds_when_story_present():
    state = initial_state("EPIC-10")
    state["current_story"] = {"id": "PROJ-1", "title": "t", "description": "d",
                               "criteria": "c", "status": "To Do", "epic_id": "EPIC-10"}
    assert route_after_fetch(state) == "validate"


def test_route_after_fetch_ends_on_error():
    state = initial_state("EPIC-10")
    state["error"] = "JIRA unreachable"
    assert route_after_fetch(state) == "end"


def test_route_after_fetch_ends_when_no_story():
    state = initial_state("EPIC-10")
    assert route_after_fetch(state) == "end"


def test_route_after_validation_proceeds_when_valid():
    state = initial_state("EPIC-10")
    state["validation_result"] = {"valid": True, "reason": "ok", "missing": []}
    assert route_after_validation(state) == "execute"


def test_route_after_validation_ends_when_invalid():
    state = initial_state("EPIC-10")
    state["validation_result"] = {"valid": False, "reason": "missing criteria", "missing": ["criteria"]}
    assert route_after_validation(state) == "end"


def test_route_after_validation_ends_when_no_result():
    state = initial_state("EPIC-10")
    assert route_after_validation(state) == "end"


def test_route_after_tests_sync_on_pass():
    state = initial_state("EPIC-10")
    state["test_results"] = {"passed": 5, "failed": 0, "errors": [], "output": ""}
    assert route_after_tests(state) == "sync"


def test_route_after_tests_retry_when_under_limit():
    state = initial_state("EPIC-10")
    state["test_results"] = {"passed": 0, "failed": 2, "errors": [], "output": ""}
    state["retry_count"] = 1  # max is 2 by default
    assert route_after_tests(state) == "retry"


def test_route_after_tests_end_when_retries_exhausted():
    state = initial_state("EPIC-10")
    state["test_results"] = {"passed": 0, "failed": 1, "errors": [], "output": ""}
    state["retry_count"] = 2  # at max
    assert route_after_tests(state) == "end"


def test_route_after_tests_end_when_no_results():
    state = initial_state("EPIC-10")
    assert route_after_tests(state) == "end"


# ---------------------------------------------------------------------------
# Full graph integration tests (all nodes mocked)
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
            "stories": [story],
            "current_story": story,
            "error": "",
        })}

    async def mock_validate(state):
        return {**state, **(validation_result or {
            "validation_result": {"valid": True, "reason": "ok", "missing": []},
            "error": "",
        })}

    async def mock_execute(state):
        return {**state, **(code_result or {
            "changed_files": ["src/auth/login.py"],
            "error": "",
        })}

    async def mock_tests(state):
        return {**state, **(test_result or {
            "test_results": {"passed": 3, "failed": 0, "errors": [], "output": "3 passed"},
            "error": "",
        })}

    async def mock_git(state):
        return {**state, **(git_result or {
            "commit_sha": "abc123",
            "branch_name": "feature/proj-42-add-login",
            "error": "",
        })}

    async def mock_jira(state):
        return {**state, **(jira_result or {
            "jira_status": "Done",
            "error": "",
        })}

    return (
        patch("src.graph.fetch_stories_node", mock_fetch),
        patch("src.graph.validate_story_node", mock_validate),
        patch("src.graph.execute_code_node", mock_execute),
        patch("src.graph.run_tests_node", mock_tests),
        patch("src.graph.sync_git_node", mock_git),
        patch("src.graph.update_jira_node", mock_jira),
    )


@pytest.mark.asyncio
async def test_full_pipeline_happy_path():
    patches = _patch_all_nodes()
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    assert result["jira_status"] == "Done"
    assert result["commit_sha"] == "abc123"
    assert result["error"] == ""


@pytest.mark.asyncio
async def test_pipeline_stops_on_fetch_error():
    patches = _patch_all_nodes(
        fetch_result={"stories": [], "current_story": None, "error": "JIRA down"}
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    assert result["jira_status"] == ""
    assert result["commit_sha"] == ""
    assert result["error"] == "JIRA down"


@pytest.mark.asyncio
async def test_pipeline_stops_on_validation_failure():
    patches = _patch_all_nodes(
        validation_result={
            "validation_result": {"valid": False, "reason": "missing criteria", "missing": ["criteria"]},
            "error": "",
        }
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    assert result["jira_status"] == ""
    assert result["commit_sha"] == ""
    assert result["validation_result"]["valid"] is False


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
        # Fail on first call, pass on second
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

    with patch("src.graph.fetch_stories_node", mock_fetch), \
         patch("src.graph.validate_story_node", mock_validate), \
         patch("src.graph.execute_code_node", mock_execute), \
         patch("src.graph.run_tests_node", mock_tests), \
         patch("src.graph.sync_git_node", mock_git), \
         patch("src.graph.update_jira_node", mock_jira):

        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    assert call_count["execute"] == 2
    assert call_count["tests"] == 2
    assert result["jira_status"] == "Done"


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
        # Always fail and always report retry_count >= max
        return {**state,
                "test_results": {"passed": 0, "failed": 1, "errors": ["fail"], "output": ""},
                "retry_count": 2,  # at or above max
                "error": ""}

    async def mock_git(state):
        return {**state, "commit_sha": "nope", "branch_name": "", "error": ""}

    async def mock_jira(state):
        return {**state, "jira_status": "Done", "error": ""}

    with patch("src.graph.fetch_stories_node", mock_fetch), \
         patch("src.graph.validate_story_node", mock_validate), \
         patch("src.graph.execute_code_node", mock_execute), \
         patch("src.graph.run_tests_node", mock_tests), \
         patch("src.graph.sync_git_node", mock_git), \
         patch("src.graph.update_jira_node", mock_jira):

        app = compile_graph()
        state = initial_state("EPIC-10")
        result = await app.ainvoke(state)

    # Pipeline should have stopped — jira never updated to Done
    assert result["jira_status"] == ""
    assert result["test_results"]["failed"] == 1
