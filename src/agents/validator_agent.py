import json

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from loguru import logger

from config.settings import settings
from src.state.sdlc_state import SDLCState, ValidationResult

_VALIDATION_PROMPT = """You are a senior Business Analyst reviewing a User Story before development begins.

Evaluate the following User Story for completeness. A complete story must have:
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


def _llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0,
    )


async def validate_story_node(state: SDLCState) -> SDLCState:
    """
    Node 2 — Use Gemini to validate the current story for completeness.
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
        llm = _llm()
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        raw = response.content.strip()

        # Strip markdown code fences if Gemini wraps the JSON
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

        logger.info(
            f"[validate_story] Story {story['id']} valid={result['valid']} — {result['reason']}"
        )
        return {**state, "validation_result": result, "error": ""}

    except json.JSONDecodeError as e:
        logger.error(f"[validate_story] Failed to parse LLM response: {e}\nRaw: {raw}")
        result = ValidationResult(valid=False, reason="LLM returned unparseable response", missing=[])
        return {**state, "validation_result": result, "error": str(e)}

    except Exception as e:
        logger.error(f"[validate_story] Failed: {e}")
        result = ValidationResult(valid=False, reason=str(e), missing=[])
        return {**state, "validation_result": result, "error": str(e)}
