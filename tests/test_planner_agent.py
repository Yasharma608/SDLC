import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.planner_agent import generate_backlog, create_backlog_in_jira


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SAMPLE_BACKLOG = {
    "project_title": "Todo App",
    "summary": "A simple task management application.",
    "epics": [
        {
            "title": "User Authentication",
            "description": "Handle user registration and login.",
            "stories": [
                {
                    "title": "As a user, I want to register so that I can create an account",
                    "description": "Build POST /auth/register endpoint.",
                    "criteria": "1. Given valid email/password, account is created.\n2. Given duplicate email, 409 is returned.",
                },
                {
                    "title": "As a user, I want to log in so that I can access my tasks",
                    "description": "Build POST /auth/login endpoint returning JWT.",
                    "criteria": "1. Given valid credentials, JWT returned.\n2. Given invalid credentials, 401 returned.",
                },
            ],
        },
        {
            "title": "Task Management",
            "description": "CRUD operations for tasks.",
            "stories": [
                {
                    "title": "As a user, I want to create a task so that I can track work",
                    "description": "Build POST /tasks endpoint.",
                    "criteria": "1. Given a title, task is created and returned.",
                },
            ],
        },
    ],
}


def _make_claude_response(payload: dict) -> MagicMock:
    block = MagicMock()
    block.text = json.dumps(payload)
    response = MagicMock()
    response.content = [block]
    return response


def _patch_anthropic(response: MagicMock):
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(return_value=response)
    return patch("anthropic.AsyncAnthropic", return_value=mock_client)


# ---------------------------------------------------------------------------
# generate_backlog tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_backlog_returns_structured_json():
    response = _make_claude_response(_SAMPLE_BACKLOG)

    with _patch_anthropic(response):
        result = await generate_backlog("Build a todo app", "PROJ")

    assert result["project_title"] == "Todo App"
    assert len(result["epics"]) == 2
    assert len(result["epics"][0]["stories"]) == 2


@pytest.mark.asyncio
async def test_generate_backlog_strips_markdown_fences():
    block = MagicMock()
    block.text = f"```json\n{json.dumps(_SAMPLE_BACKLOG)}\n```"
    fenced_response = MagicMock()
    fenced_response.content = [block]

    with _patch_anthropic(fenced_response):
        result = await generate_backlog("Build a todo app", "PROJ")

    assert result["project_title"] == "Todo App"


@pytest.mark.asyncio
async def test_generate_backlog_handles_malformed_json():
    block = MagicMock()
    block.text = "not valid json { broken"
    bad_response = MagicMock()
    bad_response.content = [block]

    with _patch_anthropic(bad_response):
        with pytest.raises(ValueError, match="unparseable"):
            await generate_backlog("Build a todo app", "PROJ")


@pytest.mark.asyncio
async def test_generate_backlog_handles_api_error():
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(side_effect=RuntimeError("API timeout"))

    with patch("anthropic.AsyncAnthropic", return_value=mock_client):
        with pytest.raises(RuntimeError, match="API timeout"):
            await generate_backlog("Build a todo app", "PROJ")


# ---------------------------------------------------------------------------
# create_backlog_in_jira tests
# ---------------------------------------------------------------------------

def _make_jira_epic(key: str, title: str) -> dict:
    return {"id": "1", "key": key, "title": title, "url": f"https://jira.test/browse/{key}"}


def _make_jira_story(key: str, title: str) -> dict:
    return {"id": "2", "key": key, "title": title, "url": f"https://jira.test/browse/{key}"}


@pytest.mark.asyncio
async def test_create_backlog_in_jira_calls_create_epic_and_story():
    epic_returns = [
        _make_jira_epic("PROJ-1", "User Authentication"),
        _make_jira_epic("PROJ-4", "Task Management"),
    ]
    story_returns = [
        _make_jira_story("PROJ-2", "As a user, I want to register..."),
        _make_jira_story("PROJ-3", "As a user, I want to log in..."),
        _make_jira_story("PROJ-5", "As a user, I want to create a task..."),
    ]

    with (
        patch("src.agents.planner_agent.create_epic", side_effect=epic_returns) as mock_epic,
        patch("src.agents.planner_agent.create_story", side_effect=story_returns) as mock_story,
    ):
        result = await create_backlog_in_jira(_SAMPLE_BACKLOG, "PROJ")

    assert mock_epic.call_count == 2
    assert mock_story.call_count == 3
    assert result["epics_created"] == 2
    assert result["stories_created"] == 3


@pytest.mark.asyncio
async def test_create_backlog_in_jira_correct_epic_linkage():
    epic_returns = [
        _make_jira_epic("PROJ-1", "User Authentication"),
        _make_jira_epic("PROJ-4", "Task Management"),
    ]
    story_returns = [
        _make_jira_story("PROJ-2", "story1"),
        _make_jira_story("PROJ-3", "story2"),
        _make_jira_story("PROJ-5", "story3"),
    ]

    with (
        patch("src.agents.planner_agent.create_epic", side_effect=epic_returns),
        patch("src.agents.planner_agent.create_story", side_effect=story_returns) as mock_story,
    ):
        await create_backlog_in_jira(_SAMPLE_BACKLOG, "PROJ")

    calls = mock_story.call_args_list
    # First two stories linked to PROJ-1
    assert calls[0].args[3] == "PROJ-1"
    assert calls[1].args[3] == "PROJ-1"
    # Third story linked to PROJ-4
    assert calls[2].args[3] == "PROJ-4"


# ---------------------------------------------------------------------------
# CLI dry-run test
# ---------------------------------------------------------------------------

def test_plan_command_dry_run_skips_jira():
    from typer.testing import CliRunner
    from main import app

    runner = CliRunner()
    response = _make_claude_response(_SAMPLE_BACKLOG)

    with (
        _patch_anthropic(response),
        patch("src.agents.planner_agent.create_backlog_in_jira") as mock_jira,
    ):
        result = runner.invoke(app, ["plan", "--problem", "Build a todo app", "--project", "PROJ", "--dry-run"])

    assert result.exit_code == 0
    mock_jira.assert_not_called()
