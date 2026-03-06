import pytest
from unittest.mock import MagicMock, patch

from src.tools.jira_tool import fetch_epic, fetch_stories, update_status, add_comment


def _mock_issue(key: str, summary: str, description: str, status: str) -> MagicMock:
    issue = MagicMock()
    issue.key = key
    issue.fields.summary = summary
    issue.fields.description = description
    issue.fields.status.name = status
    return issue


def _mock_client(monkeypatch, issues=None, transitions=None):
    client = MagicMock()
    if issues:
        client.issue.return_value = issues[0]
        client.search_issues.return_value = issues
    if transitions is not None:
        client.transitions.return_value = transitions
    with patch("src.tools.jira_tool._client", return_value=client):
        yield client


@pytest.fixture
def jira_issue():
    return _mock_issue("PROJ-42", "Add login endpoint", "Create POST /auth/login", "In Progress")


def test_fetch_epic_returns_normalized_dict(jira_issue):
    client = MagicMock()
    client.issue.return_value = jira_issue

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_epic.invoke({"epic_id": "EPIC-10"})

    assert result["id"] == "PROJ-42"
    assert result["title"] == "Add login endpoint"
    assert result["status"] == "In Progress"
    client.issue.assert_called_once_with("EPIC-10")


def test_fetch_stories_returns_list(jira_issue):
    client = MagicMock()
    client.search_issues.return_value = [jira_issue]

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_stories.invoke({"epic_id": "EPIC-10"})

    assert len(result) == 1
    assert result[0]["id"] == "PROJ-42"
    assert result[0]["epic_id"] == "EPIC-10"


def test_fetch_stories_empty_backlog():
    client = MagicMock()
    client.search_issues.return_value = []

    with patch("src.tools.jira_tool._client", return_value=client):
        result = fetch_stories.invoke({"epic_id": "EPIC-10"})

    assert result == []


def test_update_status_calls_transition():
    client = MagicMock()
    client.transitions.return_value = [
        {"id": "31", "name": "Done"},
        {"id": "21", "name": "In Progress"},
    ]

    with patch("src.tools.jira_tool._client", return_value=client):
        result = update_status.invoke({"story_id": "PROJ-42", "status": "Done"})

    client.transition_issue.assert_called_once_with("PROJ-42", "31")
    assert result["new_status"] == "Done"


def test_update_status_raises_when_transition_not_found():
    client = MagicMock()
    client.transitions.return_value = [{"id": "21", "name": "In Progress"}]

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(ValueError, match="not found"):
            update_status.invoke({"story_id": "PROJ-42", "status": "Done"})


def test_add_comment_returns_comment_id():
    client = MagicMock()
    comment = MagicMock()
    comment.id = "10001"
    client.add_comment.return_value = comment

    with patch("src.tools.jira_tool._client", return_value=client):
        result = add_comment.invoke({"story_id": "PROJ-42", "body": "Pipeline complete"})

    assert result["comment_id"] == "10001"
    assert result["story_id"] == "PROJ-42"
    client.add_comment.assert_called_once_with("PROJ-42", "Pipeline complete")


def test_fetch_epic_propagates_exception():
    client = MagicMock()
    client.issue.side_effect = ConnectionError("JIRA unreachable")

    with patch("src.tools.jira_tool._client", return_value=client):
        with pytest.raises(ConnectionError, match="JIRA unreachable"):
            fetch_epic.invoke({"epic_id": "EPIC-10"})
