"""Typer CLI for study-state management."""

from __future__ import annotations

from datetime import date

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from study_state.analytics import (
    active_course,
    build_snapshot_data,
    fragile_topics,
    past_exam_coverage,
)
from study_state.config import Settings, load_settings
from study_state.prompts import render_snapshot
from study_state.stores import NotionStudyStateClient, StudyStateStore

console = Console()
app = typer.Typer(
    help=(
        "Operate the Notion-backed study-state system. "
        "State updates are intentionally API-only for Custom GPT Actions."
    )
)
api_app = typer.Typer(help="Custom GPT API server commands.")
app.add_typer(api_app, name="api")


def _load_settings_or_exit() -> Settings:
    try:
        return load_settings()
    except ValidationError as exc:
        console.print("[red]Configuration error[/red]")
        for error in exc.errors():
            name = ".".join(str(part) for part in error["loc"])
            console.print(f"- {name}: {error['msg']}")
        raise typer.Exit(code=2) from exc


def _store() -> StudyStateStore:
    return NotionStudyStateClient(_load_settings_or_exit())


@app.command("init-check")
def init_check() -> None:
    """Verify required env vars and configured Notion databases."""

    store = _store()
    try:
        databases = store.check_databases()
    except Exception as exc:
        console.print(f"[red]Notion check failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="Study State Notion Databases")
    table.add_column("Key")
    table.add_column("Name / ID")
    for key, value in databases.items():
        table.add_row(key, value)
    console.print(table)
    console.print("[green]Notion connection OK.[/green]")


@app.command()
def report() -> None:
    """Print a richer terminal report of current state."""

    store = _store()
    today = date.today()
    topics = store.list_topics()
    questions = store.list_past_exam_questions()
    sessions = store.list_sessions()
    exams = store.list_exams()
    course = active_course(today, exams)
    data = build_snapshot_data(today, exams, topics, questions, sessions)

    console.print(render_snapshot(data))

    fragile = fragile_topics(topics, course, limit=10)
    table = Table(title=f"Fragile Topics - {course}")
    table.add_column("Topic")
    table.add_column("Strength")
    table.add_column("Errors")
    for item in fragile:
        label = item.topic if not item.subtopic else f"{item.topic} / {item.subtopic}"
        table.add_row(label, str(item.strength_score), ", ".join(item.error_types))
    console.print(table)

    completed, total, revisit = past_exam_coverage(questions, course)
    console.print(f"Past exam coverage: {completed}/{total}; revisit needed: {len(revisit)}")
    console.print(f"Recent sessions loaded: {len(sessions)}")


@api_app.command("serve")
def api_serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port"),
) -> None:
    """Run the local FastAPI server for Custom GPT Actions."""

    import uvicorn

    _load_settings_or_exit()
    from study_state.api import create_app

    uvicorn.run(create_app(), host=host, port=port, reload=False)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
