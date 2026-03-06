import re

from loguru import logger

from src.state.sdlc_state import SDLCState, TestResults
from src.tools.filesystem_tool import run_command


def _parse_pytest_output(output: str) -> tuple[int, int, list[str]]:
    """Parse pytest stdout to extract passed/failed counts and error lines."""
    passed = 0
    failed = 0
    errors: list[str] = []

    # Match summary line: "5 passed, 2 failed" or "3 passed" or "4 failed"
    summary_match = re.search(
        r"(\d+) passed|(\d+) failed|(\d+) error",
        output,
        re.IGNORECASE,
    )
    passed_match = re.search(r"(\d+) passed", output)
    failed_match = re.search(r"(\d+) failed", output)

    if passed_match:
        passed = int(passed_match.group(1))
    if failed_match:
        failed = int(failed_match.group(1))

    # Extract FAILED lines for error context
    errors = re.findall(r"^FAILED .+$", output, re.MULTILINE)

    return passed, failed, errors


async def run_tests_node(state: SDLCState) -> SDLCState:
    """
    Node 4 — Run pytest against the project and parse results.
    Updates state['test_results'] and increments retry_count on failure.
    """
    logger.info("[run_tests] Running pytest")

    try:
        result = run_command.invoke({"command": "python -m pytest tests/ -v --tb=short -q"})
        output = result.get("stdout", "") + result.get("stderr", "")
        returncode = result.get("returncode", 1)

        passed, failed, errors = _parse_pytest_output(output)

        # If no tests found, treat as passed (story may not need new tests yet)
        if passed == 0 and failed == 0:
            if "no tests ran" in output.lower() or "collected 0 items" in output.lower():
                logger.warning("[run_tests] No tests collected — treating as passed")
                passed = 0
                failed = 0
            elif returncode != 0:
                failed = 1
                errors = [output[-500:]]  # last 500 chars as context

        test_results = TestResults(
            passed=passed,
            failed=failed,
            errors=errors,
            output=output[:3000],  # cap stored output
        )

        logger.info(f"[run_tests] Results: {passed} passed, {failed} failed")

        new_retry = state["retry_count"] + 1 if failed > 0 else state["retry_count"]

        return {**state, "test_results": test_results, "retry_count": new_retry, "error": ""}

    except Exception as e:
        logger.error(f"[run_tests] Failed to run tests: {e}")
        test_results = TestResults(passed=0, failed=1, errors=[str(e)], output="")
        return {
            **state,
            "test_results": test_results,
            "retry_count": state["retry_count"] + 1,
            "error": str(e),
        }
