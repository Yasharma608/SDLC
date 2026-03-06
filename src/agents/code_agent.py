import subprocess

from claude_code_sdk import query, ClaudeCodeOptions, AssistantMessage, ResultMessage
from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState


def _build_retry_context(state: SDLCState) -> str:
    if state["retry_count"] == 0:
        return ""
    results = state.get("test_results") or {}
    errors = "\n".join(results.get("errors", []))
    output = results.get("output", "")[:1500]
    return (
        f"\n\nPREVIOUS ATTEMPT FAILED (retry {state['retry_count']}).\n"
        f"Test errors:\n{errors}\n"
        f"Test output (truncated):\n{output}\n"
        f"Fix the issues above."
    )


def _detect_changed_files(repo_path: str) -> list[str]:
    """
    Use git to detect files modified or newly created since the last commit.
    Returns both staged/unstaged changes and untracked files.
    """
    changed: set[str] = set()

    # Modified tracked files (staged + unstaged)
    for cmd in [["git", "diff", "--name-only"], ["git", "diff", "--name-only", "--cached"]]:
        result = subprocess.run(cmd, cwd=repo_path, capture_output=True, text=True)
        if result.stdout.strip():
            changed.update(result.stdout.strip().splitlines())

    # Untracked new files
    result = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=repo_path,
        capture_output=True,
        text=True,
    )
    if result.stdout.strip():
        changed.update(result.stdout.strip().splitlines())

    return sorted(changed)


async def execute_code_node(state: SDLCState) -> SDLCState:
    """
    Node 3 — Use Claude Code SDK to implement the User Story.

    Spawns a Claude Code sub-agent inside the target repository.
    The agent has full access to Read, Write, Edit, Bash, Glob, and Grep tools —
    it autonomously explores the codebase, implements the required changes,
    and verifies them. The pipeline handles git and JIRA separately.
    """
    story = state["current_story"]
    if not story:
        return {**state, "error": "No current story for code execution"}

    logger.info(
        f"[execute_code] Spawning Claude Code agent for {story['id']} "
        f"(retry={state['retry_count']})"
    )

    prompt = (
        f"You are implementing a User Story as part of an automated SDLC pipeline.\n\n"
        f"Story ID: {story['id']}\n"
        f"Title: {story['title']}\n"
        f"Description: {story['description'] or '(empty)'}\n"
        f"Acceptance Criteria: {story['criteria'] or '(empty)'}"
        f"{_build_retry_context(state)}\n\n"
        f"Rules:\n"
        f"- Implement ONLY what this story requires. Do not add unrequested features.\n"
        f"- Read existing files before modifying them to understand current patterns.\n"
        f"- Write complete file contents — never partial snippets.\n"
        f"- After implementation, run tests to verify: python -m pytest tests/ -v --tb=short\n"
        f"- Do NOT run git commands — the pipeline handles staging, committing, and pushing.\n"
        f"- When finished, provide a brief summary of every file you created or modified."
    )

    try:
        options = ClaudeCodeOptions(
            cwd=settings.git_repo_path,
            allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep"],
            max_turns=30,
        )

        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if hasattr(block, "text") and block.text:
                        # Log first 300 chars of each assistant turn for visibility
                        preview = block.text[:300].replace("\n", " ")
                        logger.debug(f"[execute_code] Agent: {preview}")

            elif isinstance(message, ResultMessage):
                if message.subtype == "error":
                    logger.error(f"[execute_code] Claude Code returned error: {message.result}")
                    return {**state, "error": str(message.result)}
                else:
                    logger.info(f"[execute_code] Claude Code finished successfully.")

        changed_files = _detect_changed_files(settings.git_repo_path)
        logger.info(f"[execute_code] Changed files: {changed_files}")
        return {**state, "changed_files": changed_files, "error": ""}

    except Exception as e:
        logger.error(f"[execute_code] Failed: {e}")
        return {**state, "error": str(e)}
