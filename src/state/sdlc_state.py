from typing import TypedDict, Any


class StoryDict(TypedDict):
    """Normalized JIRA User Story."""
    id: str           # JIRA ticket ID, e.g. "PROJ-42"
    title: str        # Story summary/title
    description: str  # Full story description
    criteria: str     # Acceptance criteria
    status: str       # Current JIRA status
    epic_id: str      # Parent Epic ID


class ValidationResult(TypedDict):
    valid: bool
    reason: str
    missing: list[str]  # Fields that are incomplete or absent


class TestResults(TypedDict):
    passed: int
    failed: int
    errors: list[str]   # Error messages from failing tests
    output: str         # Raw pytest stdout


class SDLCState(TypedDict):
    # Input
    epic_id: str                        # JIRA Epic ID to process

    # Stories
    stories: list[StoryDict]            # All stories fetched from the Epic
    current_story: StoryDict | None     # Story currently being executed

    # Validation
    validation_result: ValidationResult | None

    # Code execution
    changed_files: list[str]            # File paths modified during execution
    retry_count: int                    # Number of code generation retries so far

    # Testing
    test_results: TestResults | None

    # Git
    commit_sha: str                     # SHA of the commit after push
    branch_name: str                    # Git branch used for this story

    # JIRA outcome
    jira_status: str                    # Final JIRA status set by pipeline

    # Error tracking
    error: str                          # Error message if any node fails

    # Internal metadata
    metadata: dict[str, Any]            # Catch-all for node-specific extras

    # Multi-story results (populated after pipeline loop completes)
    story_results: list[dict]           # Per-story outcome summary


def initial_state(epic_id: str) -> SDLCState:
    """Return a blank SDLCState for a given Epic ID."""
    return SDLCState(
        epic_id=epic_id,
        stories=[],
        current_story=None,
        validation_result=None,
        changed_files=[],
        retry_count=0,
        test_results=None,
        commit_sha="",
        branch_name="",
        jira_status="",
        error="",
        metadata={},
        story_results=[],
    )
