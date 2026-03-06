import asyncio
import sys

import typer
from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.pipeline import run_pipeline
from src.state.sdlc_state import initial_state

app = typer.Typer(name="sdlc", help="Automated SDLC Pipeline — Claude")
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


def _print_story_results(final_state: dict) -> None:
    """Print a per-story Rich summary table after a multi-story pipeline run."""
    console.print()
    story_results = final_state.get("story_results") or []

    table = Table(
        title=f"SDLC Pipeline Summary — Epic {final_state.get('epic_id', '-')}",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Story", style="bold")
    table.add_column("Title")
    table.add_column("Outcome")
    table.add_column("Tests", justify="right")
    table.add_column("Commit")

    all_done = bool(story_results)
    for r in story_results:
        outcome = r.get("outcome", "-")
        if outcome == "done":
            outcome_display = "[green]Done[/green]"
            tests = f"{r.get('passed', 0)}/{r.get('passed', 0) + r.get('failed', 0)}"
            commit = r.get("commit_sha", "-")[:7] or "-"
        elif outcome == "skipped":
            outcome_display = f"[yellow]Skipped[/yellow] — {r.get('reason', '')}"
            tests = "-"
            commit = "-"
            all_done = False
        elif outcome == "dry-run":
            outcome_display = "[cyan]Dry-run[/cyan]"
            tests = "-"
            commit = "-"
        elif outcome == "error":
            outcome_display = f"[red]Error[/red] — {r.get('error', '')}"
            tests = "-"
            commit = "-"
            all_done = False
        else:
            outcome_display = outcome
            tests = "-"
            commit = "-"

        table.add_row(r.get("id", "-"), r.get("title", "-"), outcome_display, tests, commit)

    if not story_results:
        table.add_row("-", "-", "[yellow]No stories processed[/yellow]", "-", "-")
        all_done = False

    console.print(table)

    if all_done:
        console.print(Panel("[green]All stories completed successfully.[/green]", title="Success", border_style="green"))
    else:
        console.print(Panel("[yellow]Pipeline finished — some stories were skipped or errored.[/yellow]", title="Incomplete", border_style="yellow"))


def _print_summary(final_state: dict) -> None:
    """Print a single-story Rich summary table (used by the validate command)."""
    console.print()

    story = final_state.get("current_story") or {}
    test_results = final_state.get("test_results") or {}
    validation = final_state.get("validation_result") or {}

    table = Table(title="SDLC Validation Summary", show_header=True, header_style="bold cyan")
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
    elif validation.get("valid"):
        console.print(Panel(
            "[green]Story validation passed.[/green]",
            title="Success", border_style="green"
        ))
    else:
        console.print(Panel(
            "[yellow]Story validation failed.[/yellow]",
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

    Fetches all pending stories, validates them, generates code, runs tests,
    commits to Git, and closes each JIRA ticket.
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
        state = initial_state(epic_id=epic)
        logger.info(f"Starting pipeline for epic {epic}")
        final_state = asyncio.run(run_pipeline(state, dry_run=dry_run))

        _print_story_results(final_state)

        # Exit non-zero if any story errored or if there was a fetch-level error
        story_results = final_state.get("story_results") or []
        has_error = final_state.get("error") or any(r.get("outcome") == "error" for r in story_results)
        if has_error:
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Pipeline interrupted by user.[/yellow]")
        raise typer.Exit(code=130)
    except typer.Exit:
        raise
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


@app.command("create-story")
def create_story_cmd(
    epic: str = typer.Option(..., "--epic", "-e", help="JIRA Epic ID to link the story to"),
    project: str = typer.Option(..., "--project", "-p", help="JIRA project key (e.g. PROJ)"),
    title: str = typer.Option(..., "--title", "-t", help="Story summary/title"),
    description: str = typer.Option(..., "--description", "-d", help="Story description"),
    criteria: str = typer.Option("", "--criteria", "-c", help="Acceptance criteria"),
    log_level: str = typer.Option("INFO", "--log-level", "-l", help="Logging level"),
):
    """
    Create a new User Story in JIRA linked to an existing Epic.
    """
    _configure_logging(log_level)

    from src.tools.jira_tool import create_story

    console.print(Panel(
        f"[bold cyan]Create JIRA Story[/bold cyan]\n"
        f"Epic: [yellow]{epic}[/yellow]  |  Project: [yellow]{project}[/yellow]",
        border_style="cyan"
    ))

    try:
        result = create_story(
            title=title,
            description=description,
            criteria=criteria,
            epic_id=epic,
            project_key=project,
        )
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Field", style="bold")
        table.add_column("Value")
        table.add_row("Key", result["key"])
        table.add_row("Title", result["title"])
        table.add_row("URL", result["url"])
        console.print(table)
        console.print(Panel(f"[green]Story {result['key']} created successfully.[/green]", border_style="green"))
    except Exception as e:
        logger.exception(f"create-story failed: {e}")
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)


def _print_backlog_table(data: dict, dry_run: bool) -> None:
    if dry_run:
        table = Table(title=f"Backlog Preview — {data.get('project_title', '')}", show_header=True, header_style="bold cyan")
        table.add_column("#", style="bold", justify="right")
        table.add_column("Epic")
        table.add_column("# Stories", justify="right")
        for i, epic in enumerate(data.get("epics", []), 1):
            table.add_row(str(i), epic["title"], str(len(epic.get("stories", []))))
        console.print(table)
    else:
        table = Table(title=f"Backlog Created — {data.get('project_title', '')}", show_header=True, header_style="bold cyan")
        table.add_column("Epic Key", style="bold")
        table.add_column("Epic Title")
        table.add_column("Story Key", style="bold")
        table.add_column("Story Title")
        for epic in data.get("epics", []):
            first = True
            for story in epic.get("stories", []):
                table.add_row(
                    epic["key"] if first else "",
                    epic["title"] if first else "",
                    story["key"],
                    story["title"],
                )
                first = False
        console.print(table)


@app.command()
def plan(
    problem: str = typer.Option(..., "--problem", "-p", help="Natural language problem description"),
    project: str = typer.Option(..., "--project", "-k", help="JIRA project key (e.g. PROJ)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview backlog without creating in JIRA"),
    log_level: str = typer.Option("INFO", "--log-level", "-l", help="Logging level"),
):
    """
    Generate a JIRA backlog from a plain-English problem description using Claude.

    Claude breaks the problem into Epics and User Stories, then creates them all in JIRA.
    Use --dry-run to preview the backlog without making any JIRA changes.
    """
    _configure_logging(log_level)

    from src.agents.planner_agent import generate_backlog, create_backlog_in_jira

    console.print(Panel(
        f"[bold cyan]AI Backlog Planner[/bold cyan]\n"
        f"Problem: [yellow]{problem}[/yellow]  |  Project: [yellow]{project}[/yellow]  |  Dry run: [yellow]{dry_run}[/yellow]",
        border_style="cyan"
    ))

    try:
        backlog = asyncio.run(generate_backlog(problem, project))

        if dry_run:
            _print_backlog_table(backlog, dry_run=True)
            epic_count = len(backlog.get("epics", []))
            story_count = sum(len(e.get("stories", [])) for e in backlog.get("epics", []))
            console.print(Panel(
                f"[cyan]Dry-run complete. Would create {epic_count} epics and {story_count} stories in {project}.[/cyan]",
                title="Preview", border_style="cyan"
            ))
            return

        result = asyncio.run(create_backlog_in_jira(backlog, project))
        _print_backlog_table(result, dry_run=False)
        console.print(Panel(
            f"[green]Created {result['epics_created']} epics and {result['stories_created']} stories in {project}.[/green]",
            title="Success", border_style="green"
        ))

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user.[/yellow]")
        raise typer.Exit(code=130)
    except typer.Exit:
        raise
    except Exception as e:
        logger.exception(f"plan failed: {e}")
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
