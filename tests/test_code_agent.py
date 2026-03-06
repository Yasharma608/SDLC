"""
Tests for execute_code_node which uses the Claude Code SDK.

The Claude Code SDK spawns a sub-agent, so tests mock:
  - claude_code_sdk.query  — the async generator that yields messages
  - src.agents.code_agent._detect_changed_files — avoids real git subprocess
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.code_agent import execute_code_node
from src.state.sdlc_state import initial_state


@pytest.fixture
def state_with_story(sample_story):
    state = initial_state("EPIC-10")
    state["current_story"] = sample_story
    return state


def _make_result_message(success: bool = True, error_text: str = "") -> MagicMock:
    """Build a mock ResultMessage from the Claude Code SDK."""
    msg = MagicMock()
    msg.subtype = "success" if success else "error"
    msg.result = error_text if not success else "Done"
    # Make isinstance checks work for ResultMessage
    from claude_code_sdk import ResultMessage
    msg.__class__ = ResultMessage
    return msg


def _make_assistant_message(text: str) -> MagicMock:
    """Build a mock AssistantMessage with a text block."""
    from claude_code_sdk import AssistantMessage
    block = MagicMock()
    block.text = text
    msg = MagicMock()
    msg.content = [block]
    msg.__class__ = AssistantMessage
    return msg


async def _mock_query_success(*args, **kwargs):
    """Async generator simulating a successful Claude Code run."""
    yield _make_assistant_message("Reading project structure...")
    yield _make_assistant_message("Implementing the login endpoint...")
    yield _make_result_message(success=True)


async def _mock_query_error(*args, **kwargs):
    """Async generator simulating a Claude Code error."""
    yield _make_result_message(success=False, error_text="Sub-agent crashed")


@pytest.mark.asyncio
async def test_execute_code_writes_files(state_with_story):
    changed = ["src/auth/login.py", "tests/test_login.py"]

    with patch("src.agents.code_agent.query", side_effect=_mock_query_success), \
         patch("src.agents.code_agent._detect_changed_files", return_value=changed):

        result = await execute_code_node(state_with_story)

    assert result["error"] == ""
    assert "src/auth/login.py" in result["changed_files"]
    assert "tests/test_login.py" in result["changed_files"]


@pytest.mark.asyncio
async def test_execute_code_no_story_returns_error():
    state = initial_state("EPIC-10")
    result = await execute_code_node(state)
    assert result["error"] != ""
    assert result["changed_files"] == []


@pytest.mark.asyncio
async def test_execute_code_sdk_error_sets_error_field(state_with_story):
    with patch("src.agents.code_agent.query", side_effect=_mock_query_error), \
         patch("src.agents.code_agent._detect_changed_files", return_value=[]):

        result = await execute_code_node(state_with_story)

    assert "Sub-agent crashed" in result["error"]
    assert result["changed_files"] == []


@pytest.mark.asyncio
async def test_execute_code_with_retry_context(sample_story):
    """On retry, the prompt must include the previous test failure context."""
    state = initial_state("EPIC-10")
    state["current_story"] = sample_story
    state["retry_count"] = 1
    state["test_results"] = {
        "passed": 0,
        "failed": 1,
        "errors": ["AssertionError: expected 200 got 401"],
        "output": "FAILED tests/test_login.py::test_login",
    }

    captured_prompt = {}

    async def capture_query(prompt, options):
        captured_prompt["value"] = prompt
        yield _make_result_message(success=True)

    with patch("src.agents.code_agent.query", side_effect=capture_query), \
         patch("src.agents.code_agent._detect_changed_files", return_value=["src/auth/login.py"]):

        await execute_code_node(state)

    assert "PREVIOUS ATTEMPT FAILED" in captured_prompt["value"]
    assert "AssertionError" in captured_prompt["value"]


@pytest.mark.asyncio
async def test_execute_code_exception_handled_gracefully(state_with_story):
    """Unexpected exception during query should be caught and set state['error']."""
    async def crash_query(*args, **kwargs):
        raise RuntimeError("Network error")
        yield  # make it an async generator

    with patch("src.agents.code_agent.query", side_effect=crash_query):
        result = await execute_code_node(state_with_story)

    assert "Network error" in result["error"]
    assert result["changed_files"] == []
