import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.validator_agent import validate_story_node
from src.state.sdlc_state import initial_state


def _make_llm_response(valid: bool, reason: str, missing: list[str]) -> MagicMock:
    """Build a mock LLM response with the given validation payload."""
    msg = MagicMock()
    msg.content = json.dumps({"valid": valid, "reason": reason, "missing": missing})
    return msg


@pytest.mark.asyncio
async def test_valid_story_passes(base_state):
    mock_response = _make_llm_response(True, "Story is complete", [])

    with patch("src.agents.validator_agent._llm") as mock_llm_factory:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = mock_response
        mock_llm_factory.return_value = mock_llm

        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is True
    assert result["validation_result"]["missing"] == []
    assert result["error"] == ""


@pytest.mark.asyncio
async def test_incomplete_story_fails(incomplete_story):
    state = initial_state("EPIC-10")
    state["current_story"] = incomplete_story

    mock_response = _make_llm_response(
        False,
        "Story is missing description and acceptance criteria",
        ["description", "criteria"],
    )

    with patch("src.agents.validator_agent._llm") as mock_llm_factory:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = mock_response
        mock_llm_factory.return_value = mock_llm

        result = await validate_story_node(state)

    assert result["validation_result"]["valid"] is False
    assert "description" in result["validation_result"]["missing"]
    assert "criteria" in result["validation_result"]["missing"]


@pytest.mark.asyncio
async def test_no_story_in_state_returns_invalid():
    state = initial_state("EPIC-10")
    # current_story is None

    result = await validate_story_node(state)

    assert result["validation_result"]["valid"] is False
    assert result["error"] != ""


@pytest.mark.asyncio
async def test_llm_returns_malformed_json(base_state):
    bad_msg = MagicMock()
    bad_msg.content = "not valid json at all { broken"

    with patch("src.agents.validator_agent._llm") as mock_llm_factory:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = bad_msg
        mock_llm_factory.return_value = mock_llm

        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is False
    assert "unparseable" in result["validation_result"]["reason"].lower() or result["error"] != ""


@pytest.mark.asyncio
async def test_llm_response_with_markdown_fences(base_state):
    """Gemini sometimes wraps JSON in ```json ... ``` — must be stripped."""
    fenced_msg = MagicMock()
    payload = json.dumps({"valid": True, "reason": "All good", "missing": []})
    fenced_msg.content = f"```json\n{payload}\n```"

    with patch("src.agents.validator_agent._llm") as mock_llm_factory:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = fenced_msg
        mock_llm_factory.return_value = mock_llm

        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is True


@pytest.mark.asyncio
async def test_llm_exception_handled_gracefully(base_state):
    with patch("src.agents.validator_agent._llm") as mock_llm_factory:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.side_effect = RuntimeError("API timeout")
        mock_llm_factory.return_value = mock_llm

        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is False
    assert "API timeout" in result["error"]
