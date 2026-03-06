import pytest
from unittest.mock import MagicMock, patch

from src.tools.jira_tool import (
    fetch_epic, fetch_stories, update_status, add_comment,
    create_epic, create_story, _extract_criteria,
)


def _mock_issue(key: str, summary: str, description: str, status: str) -> MagicMock:
    issue = MagicMock()
    issue.key = key
    issue.fields.summary = summary
    issue.fields.description = description
    issue.fields.status.name = status
    return issue


@pytest.fixture
def jira_issue():
    return _mock_issue("PROJ-42", "Add login endpoint", "Create POST /auth/login", "In Progress")


def test_fetch_epic_returns_normalized_dict(jira_issue):
    client = MagicMock()
    client.issue.return_value = jira_issue

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_epic("EPIC-10")

    assert result["id"] == "PROJ-42"
    assert result["title"] == "Add login endpoint"
    assert result["status"] == "In Progress"
    client.issue.assert_called_once_with("EPIC-10")


def test_fetch_stories_returns_list(jira_issue):
    client = MagicMock()
    client.search_issues.return_value = [jira_issue]

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_stories("EPIC-10")

    assert len(result) == 1
    assert result[0]["id"] == "PROJ-42"
    assert result[0]["epic_id"] == "EPIC-10"


def test_fetch_stories_empty_backlog():
    client = MagicMock()
    client.search_issues.return_value = []

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_stories("EPIC-10")

    assert result == []


def test_update_status_calls_transition():
    client = MagicMock()
    client.transitions.return_value = [
        {"id": "31", "name": "Done"},
        {"id": "21", "name": "In Progress"},
    ]

    with patch("src.tools.jira_tool._client", return_value=client):
        result = update_status("PROJ-42", "Done")

    client.transition_issue.assert_called_once_with("PROJ-42", "31")
    assert result["new_status"] == "Done"


def test_update_status_raises_when_transition_not_found():
    client = MagicMock()
    client.transitions.return_value = [{"id": "21", "name": "In Progress"}]

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(ValueError, match="not found"):
            update_status("PROJ-42", "Done")


def test_add_comment_returns_comment_id():
    client = MagicMock()
    comment = MagicMock()
    comment.id = "10001"
    client.add_comment.return_value = comment

    with patch("src.tools.jira_tool._client", return_value=client):
        result = add_comment("PROJ-42", "Pipeline complete")

    assert result["comment_id"] == "10001"
    assert result["story_id"] == "PROJ-42"
    client.add_comment.assert_called_once_with("PROJ-42", "Pipeline complete")


def test_fetch_epic_propagates_exception():
    client = MagicMock()
    client.issue.side_effect = ConnectionError("JIRA unreachable")

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(ConnectionError, match="JIRA unreachable"):
            fetch_epic("EPIC-10")


# ---------------------------------------------------------------------------
# Acceptance criteria extraction
# ---------------------------------------------------------------------------

def test_extract_criteria_primary_field():
    issue = MagicMock()
    issue.fields.acceptance_criteria = "Must return 200"
    assert _extract_criteria(issue) == "Must return 200"


def test_extract_criteria_falls_back_to_customfield():
    issue = MagicMock(spec=[])  # no attributes by default
    issue.fields = MagicMock(spec=[])
    # Only customfield_10014 is present
    issue.fields.acceptance_criteria = None
    issue.fields.customfield_10014 = "AC via customfield"
    issue.fields.customfield_10016 = None
    assert _extract_criteria(issue) == "AC via customfield"


def test_extract_criteria_returns_empty_when_none_found():
    issue = MagicMock()
    issue.fields.acceptance_criteria = None
    issue.fields.customfield_10014 = None
    issue.fields.customfield_10016 = None
    assert _extract_criteria(issue) == ""


# ---------------------------------------------------------------------------
# create_epic
# ---------------------------------------------------------------------------

def test_create_epic_returns_normalized_dict():
    client = MagicMock()
    created = MagicMock()
    created.id = "10050"
    created.key = "PROJ-50"
    client.create_issue.return_value = created

    with patch("src.tools.jira_tool._client", return_value=client), \
         patch("src.tools.jira_tool.settings") as mock_settings:
        mock_settings.jira_url = "https://example.atlassian.net"
        result = create_epic("My Epic", "Epic description", "PROJ")

    assert result["key"] == "PROJ-50"
    assert result["title"] == "My Epic"
    assert "PROJ-50" in result["url"]
    client.create_issue.assert_called_once()
    fields = client.create_issue.call_args[1]["fields"]
    assert fields["issuetype"]["name"] == "Epic"
    assert fields["project"]["key"] == "PROJ"


def test_create_epic_propagates_exception():
    client = MagicMock()
    client.create_issue.side_effect = RuntimeError("JIRA API error")

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(RuntimeError, match="JIRA API error"):
            create_epic("My Epic", "desc", "PROJ")


# ---------------------------------------------------------------------------
# create_story
# ---------------------------------------------------------------------------

def test_create_story_returns_normalized_dict():
    client = MagicMock()
    created = MagicMock()
    created.id = "10051"
    created.key = "PROJ-51"
    client.create_issue.return_value = created

    with patch("src.tools.jira_tool._client", return_value=client), \
         patch("src.tools.jira_tool.settings") as mock_settings:
        mock_settings.jira_url = "https://example.atlassian.net"
        result = create_story(
            title="Add login",
            description="Create POST /auth/login",
            criteria="Returns 200 with JWT",
            epic_id="PROJ-50",
            project_key="PROJ",
        )

    assert result["key"] == "PROJ-51"
    assert result["title"] == "Add login"
    assert "PROJ-51" in result["url"]
    fields = client.create_issue.call_args[1]["fields"]
    assert fields["issuetype"]["name"] == "Story"
    assert fields["parent"]["key"] == "PROJ-50"


def test_create_story_propagates_exception():
    client = MagicMock()
    client.create_issue.side_effect = ValueError("Project not found")

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(ValueError, match="Project not found"):
            create_story("title", "desc", "AC", "EPIC-1", "PROJ")
