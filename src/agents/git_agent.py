import re

from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState
from src.tools.git_tool import create_branch, get_current_branch, stage_files, create_commit, push_branch


def _slugify(text: str) -> str:
    """Convert a story title to a git-safe branch suffix."""
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return text[:40]


async def sync_git_node(state: SDLCState) -> SDLCState:
    """
    Node 5 — Stage changed files, commit, and push to a feature branch.
    Commit message is linked to the JIRA ticket ID.
    """
    story = state["current_story"]
    changed_files = state.get("changed_files", [])

    if not story:
        logger.error("[sync_git] No current story in state")
        return {**state, "error": "No current story for git sync"}

    if not changed_files:
        logger.warning("[sync_git] No changed files to commit")
        return {**state, "commit_sha": "", "branch_name": "", "error": ""}

    story_id = story["id"]
    story_title = story["title"]
    logger.info(f"[sync_git] Syncing {len(changed_files)} file(s) for {story_id}")

    try:
        # 1. Determine or create branch
        branch_suffix = _slugify(story_title)
        branch_name = f"{settings.git_branch_prefix}{story_id.lower()}-{branch_suffix}"

        current = get_current_branch.invoke({"placeholder": ""})
        if current != branch_name:
            try:
                create_branch.invoke({"branch_name": f"{story_id.lower()}-{branch_suffix}"})
                logger.info(f"[sync_git] Created branch: {branch_name}")
            except Exception:
                # Branch may already exist — try checking out
                import git
                repo = git.Repo(settings.git_repo_path)
                repo.git.checkout(branch_name)
                logger.info(f"[sync_git] Checked out existing branch: {branch_name}")

        # 2. Stage files
        stage_files.invoke({"file_paths": changed_files})

        # 3. Commit
        commit_message = (
            f"[{story_id}] {story_title}\n\n"
            f"Story: {story_id}\n"
            f"Auto-committed by Automated SDLC pipeline"
        )
        result = create_commit.invoke({"message": commit_message})
        commit_sha = result["sha"]
        logger.info(f"[sync_git] Committed {commit_sha[:8]}")

        # 4. Push
        push_branch.invoke({"branch_name": branch_name})
        logger.info(f"[sync_git] Pushed branch: {branch_name}")

        return {
            **state,
            "commit_sha": commit_sha,
            "branch_name": branch_name,
            "error": "",
        }

    except Exception as e:
        logger.error(f"[sync_git] Failed: {e}")
        return {**state, "error": str(e), "commit_sha": "", "branch_name": ""}
