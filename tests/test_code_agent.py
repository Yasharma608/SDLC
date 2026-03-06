import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.code_agent import execute_code_node
from src.state.sdlc_state import initial_state


def _llm_response(operations: list[dict]) -> MagicMock:
    msg = MagicMock()
    msg.content = json.dumps(operations)
    return msg


@pytest.fixture
def state_with_story(sample_story):
    state = initial_state("EPIC-10")
    state["current_story"] = sample_story
    return state


@pytest.mark.asyncio
async def test_execute_code_writes_files(state_with_story):
    ops = [
        {"action": "write", "path": "src/auth/login.py", "content": "def login(): pass"},
        {"action": "write", "path": "tests/test_login.py", "content": "def test_login(): pass"},
    ]

    with patch("src.agents.code_agent._llm") as mock_llm_factory, \
         patch("src.agents.code_agent.list_directory") as mock_ls, \
         patch("src.agents.code_agent.read_file") as mock_read, \
         patch("src.agents.code_agent.write_file") as mock_write:

        mock_ls.invoke.return_value = ["src/auth/login.py"]
        mock_read.invoke.return_value = ""
        mock_write.invoke.return_value = {"path": "src/auth/login.py", "bytes": 20}

        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = _llm_response(ops)
        mock_llm_factory.return_value = mock_llm

        result = await execute_code_node(state_with_story)

    assert result["error"] == ""
    assert "src/auth/login.py" in result["changed_files"]
    assert "tests/test_login.py" in result["changed_files"]
    assert mock_write.invoke.call_count == 2


@pytest.mark.asyncio
async def test_execute_code_handles_migration_op(state_with_story):
    ops = [
        {"action": "write", "path": "src/models/user.py", "content": "class User: pass"},
        {"action": "migrate", "description": "add users table"},
    ]

    with patch("src.agents.code_agent._llm") as mock_llm_factory, \
         patch("src.agents.code_agent.list_directory") as mock_ls, \
         patch("src.agents.code_agent.read_file") as mock_read, \
         patch("src.agents.code_agent.write_file") as mock_write, \
         patch("src.agents.code_agent.run_migration") as mock_migrate:

        mock_ls.invoke.return_value = []
        mock_read.invoke.return_value = ""
        mock_write.invoke.return_value = {"path": "src/models/user.py", "bytes": 15}
        mock_migrate.invoke.return_value = {"description": "add users table"}

        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = _llm_response(ops)
        mock_llm_factory.return_value = mock_llm

        result = await execute_code_node(state_with_story)

    mock_migrate.invoke.assert_called_once_with({"description": "add users table"})
    assert result["error"] == ""


@pytest.mark.asyncio
async def test_execute_code_with_retry_context(sample_story):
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

    async def capture_invoke(messages):
        captured_prompt["content"] = messages[0].content
        msg = MagicMock()
        msg.content = json.dumps([
            {"action": "write", "path": "src/auth/login.py", "content": "fixed"}
        ])
        return msg

    with patch("src.agents.code_agent._llm") as mock_llm_factory, \
         patch("src.agents.code_agent.list_directory") as mock_ls, \
         patch("src.agents.code_agent.read_file") as mock_read, \
         patch("src.agents.code_agent.write_file") as mock_write:

        mock_ls.invoke.return_value = []
        mock_read.invoke.return_value = ""
        mock_write.invoke.return_value = {"path": "src/auth/login.py", "bytes": 5}

        mock_llm = AsyncMock()
        mock_llm.ainvoke.side_effect = capture_invoke
        mock_llm_factory.return_value = mock_llm

        result = await execute_code_node(state)

    # Retry context must appear in the prompt
    assert "PREVIOUS ATTEMPT FAILED" in captured_prompt["content"]
    assert "AssertionError" in captured_prompt["content"]


@pytest.mark.asyncio
async def test_execute_code_no_story_returns_error():
    state = initial_state("EPIC-10")
    result = await execute_code_node(state)
    assert result["error"] != ""
    assert result["changed_files"] == []


@pytest.mark.asyncio
async def test_execute_code_llm_returns_invalid_json(state_with_story):
    with patch("src.agents.code_agent._llm") as mock_llm_factory, \
         patch("src.agents.code_agent.list_directory") as mock_ls, \
         patch("src.agents.code_agent.read_file") as mock_read:

        mock_ls.invoke.return_value = []
        mock_read.invoke.return_value = ""

        bad_msg = MagicMock()
        bad_msg.content = "not json { broken"
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = bad_msg
        mock_llm_factory.return_value = mock_llm

        result = await execute_code_node(state_with_story)

    assert "invalid JSON" in result["error"] or result["error"] != ""
    assert result["changed_files"] == []
