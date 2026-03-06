import os
import pytest

# Set dummy env vars before any module imports settings
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("JIRA_URL", "https://test.atlassian.net")
os.environ.setdefault("JIRA_USER", "test@test.com")
os.environ.setdefault("JIRA_TOKEN", "test-token")
os.environ.setdefault("GIT_REPO_PATH", "/tmp/test-repo")


@pytest.fixture
def sample_story() -> dict:
    return {
        "id": "PROJ-42",
        "title": "Add user login endpoint",
        "description": "Create a POST /auth/login endpoint that accepts email and password, validates credentials, and returns a JWT token.",
        "criteria": "Given valid credentials, the endpoint returns 200 with a JWT. Given invalid credentials, it returns 401.",
        "status": "In Progress",
        "epic_id": "EPIC-10",
    }


@pytest.fixture
def incomplete_story() -> dict:
    return {
        "id": "PROJ-99",
        "title": "Do the thing",
        "description": "",
        "criteria": "",
        "status": "To Do",
        "epic_id": "EPIC-10",
    }


@pytest.fixture
def base_state(sample_story) -> dict:
    from src.state.sdlc_state import initial_state
    state = initial_state("EPIC-10")
    state["current_story"] = sample_story
    state["stories"] = [sample_story]
    return state
