from jira import JIRA
from loguru import logger

from config.settings import settings

# JIRA instances store acceptance criteria under different field names.
# Try these in order before falling back to an empty string.
_CRITERIA_FIELDS = ["acceptance_criteria", "customfield_10014", "customfield_10016"]


def _extract_criteria(issue) -> str:
    for field in _CRITERIA_FIELDS:
        val = getattr(issue.fields, field, None)
        if val:
            return str(val)
    return ""


def _client() -> JIRA:
    return JIRA(
        server=settings.jira_url,
        basic_auth=(settings.jira_user, settings.jira_token),
    )


def fetch_epic(epic_id: str) -> dict:
    """Fetch a JIRA Epic by ID and return its summary and description."""
    try:
        client = _client()
        issue = client.issue(epic_id)
        return {
            "id": issue.key,
            "title": issue.fields.summary,
            "description": issue.fields.description or "",
            "status": issue.fields.status.name,
        }
    except Exception as e:
        logger.error(f"fetch_epic failed for {epic_id}: {e}")
        raise


def fetch_stories(epic_id: str) -> list[dict]:
    """Fetch all User Stories that belong to the given Epic ID."""
    try:
        client = _client()
        jql = f'"Epic Link" = {epic_id} OR parent = {epic_id} ORDER BY created ASC'
        issues = client.search_issues(jql, maxResults=50)
        stories = []
        for issue in issues:
            stories.append({
                "id": issue.key,
                "title": issue.fields.summary,
                "description": issue.fields.description or "",
                "criteria": _extract_criteria(issue),
                "status": issue.fields.status.name,
                "epic_id": epic_id,
            })
        logger.info(f"Fetched {len(stories)} stories for epic {epic_id}")
        return stories
    except Exception as e:
        logger.error(f"fetch_stories failed for {epic_id}: {e}")
        raise


def update_status(story_id: str, status: str) -> dict:
    """Transition a JIRA ticket to the given status name (e.g. 'In Progress', 'Done')."""
    try:
        client = _client()
        transitions = client.transitions(story_id)
        match = next(
            (t for t in transitions if t["name"].lower() == status.lower()), None
        )
        if not match:
            available = [t["name"] for t in transitions]
            raise ValueError(f"Transition '{status}' not found. Available: {available}")
        client.transition_issue(story_id, match["id"])
        logger.info(f"Transitioned {story_id} to '{status}'")
        return {"story_id": story_id, "new_status": status}
    except Exception as e:
        logger.error(f"update_status failed for {story_id}: {e}")
        raise


def create_epic(title: str, description: str, project_key: str) -> dict:
    """Create a new JIRA Epic. Returns {id, key, title, url}."""
    try:
        client = _client()
        issue = client.create_issue(fields={
            "project": {"key": project_key},
            "summary": title,
            "description": description,
            "issuetype": {"name": "Epic"},
        })
        logger.info(f"Created epic {issue.key}: {title}")
        return {
            "id": issue.id,
            "key": issue.key,
            "title": title,
            "url": f"{settings.jira_url}/browse/{issue.key}",
        }
    except Exception as e:
        logger.error(f"create_epic failed: {e}")
        raise


def create_story(
    title: str,
    description: str,
    criteria: str,
    epic_id: str,
    project_key: str,
) -> dict:
    """Create a new User Story linked to an Epic. Returns {id, key, title, url}."""
    try:
        client = _client()
        issue = client.create_issue(fields={
            "project": {"key": project_key},
            "summary": title,
            "description": description,
            "issuetype": {"name": "Story"},
            "parent": {"key": epic_id},
        })
        logger.info(f"Created story {issue.key}: {title}")
        return {
            "id": issue.id,
            "key": issue.key,
            "title": title,
            "url": f"{settings.jira_url}/browse/{issue.key}",
        }
    except Exception as e:
        logger.error(f"create_story failed: {e}")
        raise


def add_comment(story_id: str, body: str) -> dict:
    """Add a comment to a JIRA ticket."""
    try:
        client = _client()
        comment = client.add_comment(story_id, body)
        logger.info(f"Added comment to {story_id} (id={comment.id})")
        return {"story_id": story_id, "comment_id": comment.id}
    except Exception as e:
        logger.error(f"add_comment failed for {story_id}: {e}")
        raise
