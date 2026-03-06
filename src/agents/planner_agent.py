import json

import anthropic
from loguru import logger

from config.settings import settings
from src.tools.jira_tool import create_epic, create_story

_SYSTEM_PROMPT = (
    "You are an expert Agile Product Owner and software architect. "
    "Your job is to decompose a problem statement into a well-structured JIRA backlog. "
    "Respond with ONLY valid JSON — no explanation, no markdown fences."
)

_PLAN_PROMPT = """Analyze the following problem statement and break it down into a JIRA backlog.

Problem: {problem}

Requirements:
- Create between 3 and 7 Epics. Each Epic represents a major module or component.
- Create between 2 and 5 User Stories per Epic. Each story must be implementable in one sprint.
- Story titles must follow the "As a <user>, I want to <action> so that <benefit>" format.
- Acceptance criteria must be concrete and testable.

Respond with ONLY valid JSON in this exact format:
{{
  "project_title": "Short name for the overall project",
  "summary": "One sentence describing the complete solution",
  "epics": [
    {{
      "title": "Epic title (module/component name)",
      "description": "What this epic covers and why it exists",
      "stories": [
        {{
          "title": "As a user, I want to ...",
          "description": "Detailed description of what to build",
          "criteria": "1. Given ... Then ...\\n2. Given ... Then ..."
        }}
      ]
    }}
  ]
}}"""


async def generate_backlog(problem: str, project_key: str) -> dict:
    """
    Call Claude API to decompose a problem into a structured JIRA backlog.
    Returns a dict with project_title, summary, and epics list.
    """
    logger.info(f"[planner] Generating backlog for project {project_key}: {problem[:80]}...")

    prompt = _PLAN_PROMPT.format(problem=problem)

    try:
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model=settings.claude_model,
            max_tokens=8192,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip()

        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        parsed = json.loads(raw)

        epics = parsed.get("epics", [])
        if not epics:
            raise ValueError("Claude returned no epics")

        logger.info(
            f"[planner] Generated {len(epics)} epics, "
            f"{sum(len(e.get('stories', [])) for e in epics)} stories total"
        )
        return parsed

    except json.JSONDecodeError as e:
        logger.error(f"[planner] Failed to parse Claude response: {e}\nRaw: {raw}")
        raise ValueError(f"Claude returned unparseable JSON: {e}") from e

    except Exception as e:
        logger.error(f"[planner] Failed: {e}")
        raise


async def create_backlog_in_jira(backlog: dict, project_key: str) -> dict:
    """
    Create epics and stories in JIRA from a backlog dict returned by generate_backlog.
    Returns a summary dict with counts and created keys.
    """
    logger.info(f"[planner] Creating backlog in JIRA project {project_key}")

    epics_created = 0
    stories_created = 0
    result_epics = []

    for epic_data in backlog["epics"]:
        epic = create_epic(epic_data["title"], epic_data["description"], project_key)
        epics_created += 1

        result_stories = []
        for story_data in epic_data["stories"]:
            story = create_story(
                story_data["title"],
                story_data["description"],
                story_data["criteria"],
                epic["key"],
                project_key,
            )
            stories_created += 1
            result_stories.append({
                "key": story["key"],
                "title": story["title"],
                "url": story["url"],
            })

        result_epics.append({
            "key": epic["key"],
            "title": epic["title"],
            "url": epic["url"],
            "stories": result_stories,
        })

    logger.info(f"[planner] Created {epics_created} epics, {stories_created} stories in {project_key}")
    return {
        "epics_created": epics_created,
        "stories_created": stories_created,
        "epics": result_epics,
    }
