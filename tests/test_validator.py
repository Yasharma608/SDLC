import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.validator_agent import validate_story_node
from src.state.sdlc_state import initial_state


def _make_claude_response(valid: bool, reason: str, missing: list[str]) -> MagicMock:
    """Build a mock Anthropic messages.create response with the given validation payload."""
    payload = json.dumps({"valid": valid, "reason": reason, "missing": missing})
    block = MagicMock()
    block.text = payload
    response = MagicMock()
    response.content = [block]
    return response


def _patch_anthropic(response: MagicMock):
    """Return a context manager that patches anthropic.AsyncAnthropic."""
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(return_value=response)
    return patch("anthropic.AsyncAnthropic", return_value=mock_client)


@pytest.mark.asyncio
async def test_valid_story_passes(base_state):
    response = _make_claude_response(True, "Story is complete", [])

    with _patch_anthropic(response):
        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is True
    assert result["validation_result"]["missing"] == []
    assert result["error"] == ""


@pytest.mark.asyncio
async def test_incomplete_story_fails(incomplete_story):
    state = initial_state("EPIC-10")
    state["current_story"] = incomplete_story

    response = _make_claude_response(
        False,
        "Story is missing description and acceptance criteria",
        ["description", "criteria"],
    )

    with _patch_anthropic(response):
        result = await validate_story_node(state)

    assert result["validation_result"]["valid"] is False
    assert "description" in result["validation_result"]["missing"]
    assert "criteria" in result["validation_result"]["missing"]


@pytest.mark.asyncio
async def test_no_story_in_state_returns_invalid():
    state = initial_state("EPIC-10")
    # current_story is None — no API call needed

    result = await validate_story_node(state)

    assert result["validation_result"]["valid"] is False
    assert result["error"] != ""


@pytest.mark.asyncio
async def test_claude_returns_malformed_json(base_state):
    block = MagicMock()
    block.text = "not valid json at all { broken"
    bad_response = MagicMock()
    bad_response.content = [block]

    with _patch_anthropic(bad_response):
        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is False
    assert "unparseable" in result["validation_result"]["reason"].lower() or result["error"] != ""


@pytest.mark.asyncio
async def test_claude_response_with_markdown_fences(base_state):
    """Claude sometimes wraps JSON in ```json ... ``` — must be stripped."""
    payload = json.dumps({"valid": True, "reason": "All good", "missing": []})
    block = MagicMock()
    block.text = f"```json\n{payload}\n```"
    fenced_response = MagicMock()
    fenced_response.content = [block]

    with _patch_anthropic(fenced_response):
        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is True


@pytest.mark.asyncio
async def test_api_exception_handled_gracefully(base_state):
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(side_effect=RuntimeError("API timeout"))

    with patch("anthropic.AsyncAnthropic", return_value=mock_client):
        result = await validate_story_node(base_state)

    assert result["validation_result"]["valid"] is False
    assert "API timeout" in result["error"]
