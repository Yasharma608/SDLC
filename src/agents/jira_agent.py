from loguru import logger

from src.state.sdlc_state import SDLCState, StoryDict
from src.tools.jira_tool import fetch_epic, fetch_stories, update_status, add_comment


async def fetch_stories_node(state: SDLCState) -> SDLCState:
    """
    Node 1 — Fetch Epic and its User Stories from JIRA.
    Populates state['stories'] and sets state['current_story'] to the first pending story.
    """
    epic_id = state["epic_id"]
    logger.info(f"[fetch_stories] Fetching epic {epic_id}")

    try:
        epic = fetch_epic.invoke({"epic_id": epic_id})
        logger.info(f"[fetch_stories] Epic: {epic['title']}")

        raw_stories = fetch_stories.invoke({"epic_id": epic_id})

        # Filter to only stories not yet Done
        pending = [s for s in raw_stories if s["status"].lower() != "done"]
        logger.info(f"[fetch_stories] {len(pending)} pending stories out of {len(raw_stories)}")

        if not pending:
            logger.warning(f"[fetch_stories] No pending stories found for {epic_id}")
            return {**state, "stories": [], "current_story": None, "error": "No pending stories"}

        stories: list[StoryDict] = [
            StoryDict(
                id=s["id"],
                title=s["title"],
                description=s["description"],
                criteria=s.get("criteria", ""),
                status=s["status"],
                epic_id=epic_id,
            )
            for s in pending
        ]

        return {
            **state,
            "stories": stories,
            "current_story": stories[0],
            "error": "",
        }

    except Exception as e:
        logger.error(f"[fetch_stories] Failed: {e}")
        return {**state, "error": str(e)}


async def update_jira_node(state: SDLCState) -> SDLCState:
    """
    Node 6 — Transition JIRA ticket to Done and add a summary comment.
    """
    story = state["current_story"]
    if not story:
        logger.warning("[update_jira] No current story to update")
        return {**state, "jira_status": "skipped"}

    story_id = story["id"]
    logger.info(f"[update_jira] Closing ticket {story_id}")

    try:
        update_status.invoke({"story_id": story_id, "status": "Done"})

        test_results = state.get("test_results") or {}
        passed = test_results.get("passed", 0)
        failed = test_results.get("failed", 0)
        commit_sha = state.get("commit_sha", "N/A")
        branch = state.get("branch_name", "N/A")

        comment = (
            f"*Automated SDLC pipeline completed.*\n\n"
            f"- Commit: `{commit_sha}`\n"
            f"- Branch: `{branch}`\n"
            f"- Tests: {passed} passed, {failed} failed\n"
        )
        add_comment.invoke({"story_id": story_id, "body": comment})

        logger.info(f"[update_jira] Ticket {story_id} transitioned to Done")
        return {**state, "jira_status": "Done"}

    except Exception as e:
        logger.error(f"[update_jira] Failed: {e}")
        return {**state, "error": str(e), "jira_status": "failed"}
