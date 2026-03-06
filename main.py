import asyncio
import sys

import typer
from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.graph import compile_graph
from src.state.sdlc_state import initial_state

app = typer.Typer(name="sdlc", help="Automated SDLC Pipeline — LangGraph + Gemini")
console = Console()


def _configure_logging(log_level: str) -> None:
    logger.remove()
    logger.add(
        sys.stderr,
        level=log_level.upper(),
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        "sdlc.log",
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
    )


def _print_summary(final_state: dict) -> None:
    """Print a Rich summary table of the pipeline run."""
    console.print()

    story = final_state.get("current_story") or {}
    test_results = final_state.get("test_results") or {}
    validation = final_state.get("validation_result") or {}

    table = Table(title="SDLC Pipeline Summary", show_header=True, header_style="bold cyan")
    table.add_column("Field", style="bold")
    table.add_column("Value")

    table.add_row("Epic", final_state.get("epic_id", "-"))
    table.add_row("Story", f"{story.get('id', '-')} — {story.get('title', '-')}")
    table.add_row("Validation", "PASS" if validation.get("valid") else f"FAIL — {validation.get('reason', '-')}")
    table.add_row("Tests Passed", str(test_results.get("passed", "-")))
    table.add_row("Tests Failed", str(test_results.get("failed", "-")))
    table.add_row("Commit SHA", final_state.get("commit_sha") or "-")
    table.add_row("Branch", final_state.get("branch_name") or "-")
    table.add_row("JIRA Status", final_state.get("jira_status") or "-")
    table.add_row("Error", final_state.get("error") or "None")

    console.print(table)

    if final_state.get("error"):
        console.print(Panel(
            f"[red]Pipeline ended with error:[/red]\n{final_state['error']}",
            title="Error", border_style="red"
        ))
    elif final_state.get("jira_status") == "Done":
        console.print(Panel(
            "[green]Pipeline completed successfully.[/green]",
            title="Success", border_style="green"
        ))
    else:
        console.print(Panel(
            "[yellow]Pipeline ended without completing all steps.[/yellow]",
            title="Incomplete", border_style="yellow"
        ))


@app.command()
def run(
    epic: str = typer.Option(..., "--epic", "-e", help="JIRA Epic ID to process (e.g. EPIC-123)"),
    log_level: str = typer.Option("INFO", "--log-level", "-l", help="Logging level (DEBUG, INFO, WARNING)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and plan only — do not write files or push git"),
):
    """
    Run the full Automated SDLC pipeline for a JIRA Epic.

    Fetches stories, validates them, generates code, runs tests,
    commits to Git, and closes the JIRA ticket.
    """
    _configure_logging(log_level)

    console.print(Panel(
        f"[bold cyan]Automated SDLC Pipeline[/bold cyan]\n"
        f"Epic: [yellow]{epic}[/yellow]  |  Dry run: [yellow]{dry_run}[/yellow]",
        border_style="cyan"
    ))

    if dry_run:
        console.print("[yellow]Dry-run mode: pipeline will stop after validation.[/yellow]")

    try:
        graph = compile_graph()
        state = initial_state(epic_id=epic)

        logger.info(f"Starting pipeline for epic {epic}")
        final_state = asyncio.run(graph.ainvoke(state))

        _print_summary(final_state)

        # Exit with non-zero code if pipeline did not complete successfully
        if final_state.get("error") or final_state.get("jira_status") != "Done":
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Pipeline interrupted by user.[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        logger.exception(f"Unhandled error: {e}")
        console.print(f"[red]Fatal error:[/red] {e}")
        raise typer.Exit(code=1)


@app.command()
def validate(
    epic: str = typer.Option(..., "--epic", "-e", help="JIRA Epic ID to validate stories for"),
    log_level: str = typer.Option("INFO", "--log-level", "-l", help="Logging level"),
):
    """
    Fetch and validate stories for a JIRA Epic without executing any code changes.
    Useful for a pre-flight check before running the full pipeline.
    """
    _configure_logging(log_level)

    console.print(Panel(
        f"[bold cyan]Story Validation Only[/bold cyan]\nEpic: [yellow]{epic}[/yellow]",
        border_style="cyan"
    ))

    from src.agents.jira_agent import fetch_stories_node
    from src.agents.validator_agent import validate_story_node

    async def _run():
        state = initial_state(epic_id=epic)
        state = await fetch_stories_node(state)
        if state.get("error") or not state.get("current_story"):
            console.print(f"[red]Fetch failed:[/red] {state.get('error', 'No stories found')}")
            return state
        state = await validate_story_node(state)
        return state

    final_state = asyncio.run(_run())
    _print_summary(final_state)

    validation = final_state.get("validation_result") or {}
    if not validation.get("valid"):
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
