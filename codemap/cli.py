"""CodeMap CLI — `codemap scan <target>` produces a standalone HTML artifact."""

import asyncio
import re
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from codemap.client import MiMoClient
from codemap.tracker import TokenTracker
from codemap.config import settings
from codemap.pipeline import Pipeline
from codemap.renderer import render_artifact


app = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()


def _slug(text: str, max_len: int = 60) -> str:
    text = text.strip().rstrip("/").split("/")[-1]
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len] or "codemap"


@app.command()
def scan(
    target: str = typer.Argument(..., help="Local repo path or GitHub URL."),
    output: Path = typer.Option(None, "--output", "-o", help="Output HTML path."),
    depth: str = typer.Option(None, "--depth", "-d", help="quick | standard | deep"),
    lang: str = typer.Option("auto", "--lang", "-l", help="auto | en | id"),
):
    """Run the analysis pipeline and emit a standalone HTML artifact."""
    chosen_depth = depth or settings.depth
    if output is None:
        Path("output").mkdir(exist_ok=True)
        output = Path("output") / f"{_slug(target)}.html"

    client = MiMoClient(
        api_key=settings.mimo_api_key,
        base_url=settings.mimo_base_url,
        model=settings.mimo_model,
    )
    tracker = TokenTracker(
        daily_budget=settings.daily_token_budget,
        persist_path=str(Path("output") / ".tokens.json"),
    )
    pipeline = Pipeline(client, tracker)

    console.print(f"[bold magenta]CodeMap[/bold magenta] — analyzing: [cyan]{target}[/cyan]")
    console.print(f"[dim]Depth: {chosen_depth} · Output: {output}[/dim]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        tasks = {}

        def cb(stage, status="", **kw):
            label = {
                "load": "Loading repo…",
                "index": "Indexing & framework detect…",
                "read": "Reading files (parallel)…",
                "graph": "Building dependency graph…",
                "flow": "Tracing flows…",
                "concepts": "Extracting domain concepts…",
                "write": "Writing architecture…",
            }.get(stage, stage)
            if status == "start":
                tasks[stage] = progress.add_task(label, total=None)
            elif status == "done":
                tid = tasks.get(stage)
                if tid is not None:
                    detail = ", ".join(f"{k}={v}" for k, v in kw.items())
                    progress.update(
                        tid,
                        description=f"[green]✓[/green] {label} {detail}",
                        completed=1,
                        total=1,
                    )

        result = asyncio.run(pipeline.run(target, depth=chosen_depth, progress_cb=cb, lang=lang))

    if result.get("error") and not result.get("article_md"):
        console.print(f"[red]Error: {result['error']}[/red]")
        raise typer.Exit(1)

    html = render_artifact(result)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")

    console.print()
    console.print(f"[green]✓[/green] Artifact written to [bold]{output}[/bold]")
    console.print(f"  · {result.get('total_tokens', 0)} tokens · {result.get('elapsed_seconds', 0)}s")
    console.print(f"  · {len(result.get('files', []))} files · {len(result.get('graph', {}).get('edges', []))} edges")
    console.print(f"  · {len(result.get('concepts', []))} concepts · {len(result.get('flows', []))} flows")


@app.command()
def stats():
    """Show token usage statistics."""
    tracker = TokenTracker(
        daily_budget=settings.daily_token_budget,
        persist_path=str(Path("output") / ".tokens.json"),
    )
    s = tracker.stats()
    console.print(s)


def main():
    app()


if __name__ == "__main__":
    main()
