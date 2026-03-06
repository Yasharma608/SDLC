import json

import anthropic
from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState, ValidationResult

_SYSTEM_PROMPT = (
    "You are a senior Business Analyst reviewing a User Story before development begins. "
    "Respond with ONLY valid JSON — no explanation, no markdown fences."
)

_VALIDATION_PROMPT = """Evaluate the following User Story for completeness. A complete story must have:
1. A clear, specific description of what needs to be built
2. Defined acceptance criteria (how we know it's done)
3. A bounded, implementable scope (not too vague or too large)

User Story:
Title: {title}
Description: {description}
Acceptance Criteria: {criteria}

Respond with ONLY valid JSON in this exact format:
{{
  "valid": true or false,
  "reason": "one sentence explanation",
  "missing": ["list", "of", "missing", "fields"]
}}"""


async def validate_story_node(state: SDLCState) -> SDLCState:
    """
    Node 2 — Use Claude to validate the current story for completeness.
    Sets state['validation_result'] with valid/reason/missing fields.
    """
    story = state["current_story"]
    if not story:
        logger.error("[validate_story] No current story in state")
        return {
            **state,
            "validation_result": ValidationResult(valid=False, reason="No story to validate", missing=[]),
            "error": "No current story",
        }

    logger.info(f"[validate_story] Validating story {story['id']}: {story['title']}")

    prompt = _VALIDATION_PROMPT.format(
        title=story["title"],
        description=story["description"] or "(empty)",
        criteria=story["criteria"] or "(empty)",
    )

    try:
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model=settings.claude_model,
            max_tokens=512,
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
        result = ValidationResult(
            valid=bool(parsed.get("valid", False)),
            reason=str(parsed.get("reason", "")),
            missing=list(parsed.get("missing", [])),
        )

        logger.info(f"[validate_story] Story {story['id']} valid={result['valid']} — {result['reason']}")
        return {**state, "validation_result": result, "error": ""}

    except json.JSONDecodeError as e:
        logger.error(f"[validate_story] Failed to parse Claude response: {e}\nRaw: {raw}")
        result = ValidationResult(valid=False, reason="Claude returned unparseable response", missing=[])
        return {**state, "validation_result": result, "error": str(e)}

    except Exception as e:
        logger.error(f"[validate_story] Failed: {e}")
        result = ValidationResult(valid=False, reason=str(e), missing=[])
        return {**state, "validation_result": result, "error": str(e)}
