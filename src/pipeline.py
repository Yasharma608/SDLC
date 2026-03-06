from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState, initial_state
from src.agents.jira_agent import fetch_stories_node, update_jira_node
from src.agents.validator_agent import validate_story_node
from src.agents.code_agent import execute_code_node
from src.agents.test_agent import run_tests_node
from src.agents.git_agent import sync_git_node


async def run_pipeline(state: SDLCState, dry_run: bool = False) -> SDLCState:
    """
    Run the full Automated SDLC pipeline for all pending stories in an Epic.

    Flow (per story):
        fetch_stories (once)
            → (no stories / error) → END
        for each story:
            validate_story
                → (invalid) → record "skipped", next story
            [dry_run=True] → record "dry-run", next story
            execute_code → run_tests
                → (tests pass) → sync_git → update_jira → record "done"
                → (tests fail, retries left) → execute_code (loop)
                → (retries exhausted or error) → record "error", next story
    """
    # Step 1: Fetch all stories from JIRA once
    state = await fetch_stories_node(state)
    if state["error"] or not state["stories"]:
        logger.warning(f"[pipeline] Stopping after fetch: {state['error'] or 'no stories'}")
        return state

    results: list[dict] = []

    for story in state["stories"]:
        story_id = story["id"]
        logger.info(f"[pipeline] Processing story {story_id}: {story['title']}")

        # Fresh state per story so retries and test results don't bleed across
        story_state = {
            **initial_state(state["epic_id"]),
            "stories": state["stories"],
            "current_story": story,
        }

        # Step 2: Validate with Claude
        story_state = await validate_story_node(story_state)
        vr = story_state.get("validation_result") or {}
        if not vr.get("valid"):
            reason = vr.get("reason", "unknown")
            logger.warning(f"[pipeline] {story_id} failed validation — {reason}")
            results.append({
                "id": story_id,
                "title": story["title"],
                "outcome": "skipped",
                "reason": reason,
            })
            continue

        # Step 3: Honour dry-run — stop after validation
        if dry_run:
            logger.info(f"[pipeline] Dry-run: skipping code execution for {story_id}.")
            results.append({"id": story_id, "title": story["title"], "outcome": "dry-run"})
            continue

        # Step 4+5: Execute code with automatic retry on test failure
        success = False
        while True:
            story_state = await execute_code_node(story_state)
            if story_state["error"]:
                logger.error(f"[pipeline] Code execution failed for {story_id}: {story_state['error']}")
                break

            story_state = await run_tests_node(story_state)
            test_results = story_state.get("test_results")

            if not test_results or test_results["failed"] == 0:
                logger.info(f"[pipeline] Tests passed for {story_id}.")
                success = True
                break

            if story_state["retry_count"] >= settings.max_code_retries:
                logger.error(
                    f"[pipeline] Max retries ({settings.max_code_retries}) reached for {story_id} — "
                    f"{test_results['failed']} test(s) still failing."
                )
                break

            logger.warning(
                f"[pipeline] {test_results['failed']} test(s) failed for {story_id}. "
                f"Retrying (attempt {story_state['retry_count']}/{settings.max_code_retries})..."
            )

        if not success:
            results.append({
                "id": story_id,
                "title": story["title"],
                "outcome": "error",
                "error": story_state.get("error") or "tests failed after max retries",
            })
            continue

        # Step 6: Commit and push to git
        story_state = await sync_git_node(story_state)
        if story_state["error"]:
            logger.error(f"[pipeline] Git sync failed for {story_id}: {story_state['error']}")
            results.append({
                "id": story_id,
                "title": story["title"],
                "outcome": "error",
                "error": story_state["error"],
            })
            continue

        # Step 7: Transition JIRA ticket to Done
        story_state = await update_jira_node(story_state)
        tr = story_state.get("test_results") or {}
        results.append({
            "id": story_id,
            "title": story["title"],
            "outcome": "done",
            "commit_sha": story_state.get("commit_sha", ""),
            "passed": tr.get("passed", 0),
            "failed": tr.get("failed", 0),
        })

    return {**state, "story_results": results}
