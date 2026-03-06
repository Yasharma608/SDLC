from langgraph.graph import StateGraph, END

from config.settings import settings
from src.state.sdlc_state import SDLCState
from src.agents.jira_agent import fetch_stories_node, update_jira_node
from src.agents.validator_agent import validate_story_node
from src.agents.code_agent import execute_code_node
from src.agents.test_agent import run_tests_node
from src.agents.git_agent import sync_git_node


# ---------------------------------------------------------------------------
# Conditional edge routers
# ---------------------------------------------------------------------------

def route_after_fetch(state: SDLCState) -> str:
    """Stop if no pending stories or an error occurred during fetch."""
    if state.get("error") or not state.get("current_story"):
        return "end"
    return "validate"


def route_after_validation(state: SDLCState) -> str:
    """Stop if the story failed validation."""
    result = state.get("validation_result")
    if not result or not result.get("valid"):
        return "end"
    return "execute"


def route_after_tests(state: SDLCState) -> str:
    """
    - pass   → proceed to git sync
    - retry  → go back to execute_code (if retries remaining)
    - end    → retries exhausted or hard error
    """
    results = state.get("test_results")
    if not results:
        return "end"

    if results["failed"] == 0:
        return "sync"

    if state["retry_count"] < settings.max_code_retries:
        return "retry"

    return "end"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    graph = StateGraph(SDLCState)

    # Register nodes
    graph.add_node("fetch_stories", fetch_stories_node)
    graph.add_node("validate_story", validate_story_node)
    graph.add_node("execute_code", execute_code_node)
    graph.add_node("run_tests", run_tests_node)
    graph.add_node("sync_git", sync_git_node)
    graph.add_node("update_jira", update_jira_node)

    # Entry point
    graph.set_entry_point("fetch_stories")

    # Edges
    graph.add_conditional_edges(
        "fetch_stories",
        route_after_fetch,
        {"validate": "validate_story", "end": END},
    )
    graph.add_conditional_edges(
        "validate_story",
        route_after_validation,
        {"execute": "execute_code", "end": END},
    )
    graph.add_edge("execute_code", "run_tests")
    graph.add_conditional_edges(
        "run_tests",
        route_after_tests,
        {"sync": "sync_git", "retry": "execute_code", "end": END},
    )
    graph.add_edge("sync_git", "update_jira")
    graph.add_edge("update_jira", END)

    return graph


def compile_graph():
    """Return a compiled, runnable LangGraph app."""
    return build_graph().compile()
