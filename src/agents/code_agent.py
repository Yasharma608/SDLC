import json

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState
from src.tools.filesystem_tool import list_directory, read_file, write_file
from src.tools.db_tool import run_migration

_CODE_PROMPT = """You are a senior Python developer implementing a User Story.

User Story:
Title: {title}
Description: {description}
Acceptance Criteria: {criteria}

Current repository structure:
{file_listing}

Relevant existing file contents:
{file_contents}

{retry_context}

Instructions:
- Implement ONLY what is required by this story. Do not add unrequested features.
- Return a JSON array of file operations to perform.
- For each operation specify: "action" (write or delete), "path" (relative to repo root), "content" (full file content for write).
- If a database migration is needed, include one operation with action "migrate" and "description" as the migration message.

Respond with ONLY a valid JSON array. Example:
[
  {{"action": "write", "path": "src/feature/new_module.py", "content": "...full content..."}},
  {{"action": "write", "path": "tests/test_new_module.py", "content": "...full content..."}}
]"""

_RELEVANT_EXTENSIONS = {".py", ".toml", ".yaml", ".yml", ".json", ".env.example", ".md", ".sql"}
_MAX_FILES_TO_READ = 10
_MAX_FILE_CHARS = 3000


def _llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.2,
    )


def _build_retry_context(state: SDLCState) -> str:
    if state["retry_count"] == 0:
        return ""
    results = state.get("test_results") or {}
    errors = "\n".join(results.get("errors", []))
    output = results.get("output", "")[:1500]
    return (
        f"PREVIOUS ATTEMPT FAILED (retry {state['retry_count']}).\n"
        f"Test errors:\n{errors}\n"
        f"Test output (truncated):\n{output}\n"
        f"Fix the issues above.\n"
    )


def _select_relevant_files(all_files: list[str], story: dict) -> list[str]:
    """Pick the most likely relevant files based on story keywords."""
    keywords = (story["title"] + " " + story["description"]).lower().split()
    scored = []
    for path in all_files:
        if not any(path.endswith(ext) for ext in _RELEVANT_EXTENSIONS):
            continue
        score = sum(1 for kw in keywords if kw in path.lower())
        scored.append((score, path))
    scored.sort(reverse=True)
    return [p for _, p in scored[:_MAX_FILES_TO_READ]]


async def execute_code_node(state: SDLCState) -> SDLCState:
    """
    Node 3 — Use Gemini to interpret the story and apply code changes.
    Reads existing files, generates operations, writes results to disk.
    """
    story = state["current_story"]
    if not story:
        return {**state, "error": "No current story for code execution"}

    logger.info(f"[execute_code] Starting for story {story['id']} (retry={state['retry_count']})")

    try:
        # 1. Get file listing
        all_files = list_directory.invoke({"path": ""})
        relevant_files = _select_relevant_files(all_files, story)
        file_listing = "\n".join(all_files[:80])  # cap listing at 80 entries

        # 2. Read relevant file contents
        file_contents_parts = []
        for path in relevant_files:
            content = read_file.invoke({"path": path})
            if content:
                truncated = content[:_MAX_FILE_CHARS]
                file_contents_parts.append(f"### {path}\n```\n{truncated}\n```")
        file_contents = "\n\n".join(file_contents_parts) or "(no relevant files found)"

        # 3. Build prompt
        prompt = _CODE_PROMPT.format(
            title=story["title"],
            description=story["description"] or "(empty)",
            criteria=story["criteria"] or "(empty)",
            file_listing=file_listing,
            file_contents=file_contents,
            retry_context=_build_retry_context(state),
        )

        # 4. Call Gemini
        llm = _llm()
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        raw = response.content.strip()

        # Strip markdown fences
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        operations: list[dict] = json.loads(raw)
        logger.info(f"[execute_code] Gemini returned {len(operations)} operation(s)")

        # 5. Apply operations
        changed_files = []
        for op in operations:
            action = op.get("action", "write")
            path = op.get("path", "")

            if action == "write" and path:
                write_file.invoke({"path": path, "content": op.get("content", "")})
                changed_files.append(path)
                logger.info(f"[execute_code] Wrote: {path}")

            elif action == "migrate":
                description = op.get("description", "auto migration")
                run_migration.invoke({"description": description})
                logger.info(f"[execute_code] Ran migration: {description}")

            elif action == "delete" and path:
                # Soft delete — write empty marker rather than hard delete
                logger.warning(f"[execute_code] Delete requested for {path} — skipping (manual review needed)")

        logger.info(f"[execute_code] Done. Changed files: {changed_files}")
        return {**state, "changed_files": changed_files, "error": ""}

    except json.JSONDecodeError as e:
        logger.error(f"[execute_code] JSON parse error: {e}")
        return {**state, "error": f"LLM returned invalid JSON: {e}"}

    except Exception as e:
        logger.error(f"[execute_code] Failed: {e}")
        return {**state, "error": str(e)}
